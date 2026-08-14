"""
The multi-agent pipeline. Each agent is just a function that:
  1. builds a specific prompt for its one narrow job
  2. sends it to the local Ollama model
  3. parses the response

This file needs Ollama running locally (see README) -- it won't run in a sandbox
with no internet, but it WILL run on your own laptop once Ollama is installed.
"""
import requests
import json
import re

from schema_introspect import get_schema_description
from validator import validate_sql, execute_sql
from empty_result_diagnosis import diagnose_empty_result

OLLAMA_URL = "http://localhost:11434/api/generate"

# Configurable without editing code: set the MODEL_NAME environment variable
# to switch models. Defaults to the PROVEN 7b model (100% on your benchmark) --
# for placements/interviews, a correct-but-slower demo beats a fast-but-wrong
# one. For quick dev iteration where speed matters more than accuracy, run:
#   Windows:  set MODEL_NAME=qwen2.5-coder:3b && python benchmark.py
import os
MODEL_NAME = os.environ.get("MODEL_NAME", "qwen2.5-coder:7b")

MAX_RETRIES = 3  # how many times the SQL Generator gets to fix itself


def call_model(prompt: str, max_tokens: int = 300) -> str:
    """
    Sends a prompt to the local Ollama model and returns its text response.

    max_tokens caps how much the model is allowed to generate (Ollama's
    num_predict) -- capping this is one of the biggest speed levers available:
    a model that could ramble for 800 tokens but only needs 100 wastes most
    of its time generating text nobody needs. keep_alive keeps the model
    loaded in memory between calls so it doesn't have to reload its weights
    from disk on every single agent call within one pipeline run.
    """
    response = requests.post(
        OLLAMA_URL,
        json={
            "model": MODEL_NAME,
            "prompt": prompt,
            "stream": False,
            "keep_alive": "30m",
            "options": {"num_predict": max_tokens},
        },
        timeout=300,
    )
    response.raise_for_status()
    return response.json()["response"].strip()


# ---------------------------------------------------------------------------
# AGENT 1: Planner
# Job: turn a possibly complex question into a short, explicit plan.
# This is what makes the system "agentic" rather than one giant prompt --
# it reasons about the STEPS before jumping to code.
# ---------------------------------------------------------------------------
def planner_agent(question: str, schema: str) -> str:
    prompt = f"""You are a database query planner. Given the database schema and a
question, write a SHORT numbered plan (2-4 steps, one line each) describing
which tables to use, what to join, and what to filter/aggregate. Do NOT write
SQL yet -- just the plan. Be brief, no explanations.

DATABASE SCHEMA:
{schema}

QUESTION: {question}

PLAN:"""
    return call_model(prompt, max_tokens=150)


# ---------------------------------------------------------------------------
# AGENT 2: SQL Generator
# Job: turn the plan into an actual SQL query. Takes optional error feedback
# from a previous failed attempt so it can self-correct.
# ---------------------------------------------------------------------------
def sql_generator_agent(question: str, schema: str, plan: str, error_feedback: str = None) -> str:
    feedback_block = ""
    if error_feedback:
        feedback_block = f"""
Your previous attempt was INVALID for this reason: {error_feedback}
Fix the query and try again."""

    prompt = f"""You are a SQL generator. Write ONE valid SQLite SELECT query that
answers the question, using only the tables/columns in the schema below.
Output ONLY the SQL query, nothing else -- no explanation, no markdown formatting,
no ```sql code blocks.

IMPORTANT aggregation rule: invoices.total is the total for an ENTIRE invoice,
which may contain multiple items across different tracks/genres/artists. When a
question asks for revenue/sales attributable to a specific track, genre, artist,
or album, you must compute it from invoice_items (unit_price * quantity) -- NOT
by summing invoices.total, since that double-counts and misattributes revenue
across whatever else was in the same invoice. Only use invoices.total when the
question is genuinely about invoice-level totals (e.g. total revenue overall,
or per customer).

DATABASE SCHEMA:
{schema}

QUESTION: {question}

PLAN:
{plan}
{feedback_block}

SQL QUERY:"""
    raw = call_model(prompt, max_tokens=250)
    return clean_sql(raw)


def clean_sql(raw: str) -> str:
    """Strips markdown code fences and stray text the model sometimes adds."""
    raw = re.sub(r"```sql|```", "", raw).strip()
    # If the model added explanation text, try to isolate the SELECT statement
    match = re.search(r"(SELECT.*)", raw, re.IGNORECASE | re.DOTALL)
    if match:
        raw = match.group(1)
    return raw.strip().rstrip(";")


# ---------------------------------------------------------------------------
# AGENT 3: Validator -- already built in validator.py, reused here.
# Deliberately NOT an AI call. Rule-based validation is more reliable than
# asking another LLM to check the first LLM's work.
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# AGENT 4: Explainer
# Job: turn raw query result rows into a plain-language answer.
# ---------------------------------------------------------------------------
def explainer_agent(question: str, columns: list, rows: list) -> str:
    # Cap how many rows we show the model, to keep prompts small
    preview_rows = rows[:15]
    result_text = f"Columns: {columns}\nRows: {preview_rows}"
    if len(rows) > 15:
        result_text += f"\n(...and {len(rows) - 15} more rows not shown)"

    prompt = f"""You are explaining database query results to a non-technical user.
Given the original question and the query results below, write a short, direct,
plain-language answer (2-4 sentences). Mention specific numbers/names from the
results. Do not mention SQL or databases in your answer.

QUESTION: {question}

QUERY RESULTS:
{result_text}

ANSWER:"""
    return call_model(prompt, max_tokens=150)


# ---------------------------------------------------------------------------
# AGENT 5: Reviser
# Job: when a query executes successfully but returns 0 rows, and we've
# detected the likely cause (a filter value that doesn't match what's
# actually in the data -- e.g. "Bengaluru" vs the data's "Bangalore"),
# give the model a chance to fix ONLY that value and try again.
# ---------------------------------------------------------------------------
def reviser_agent(question: str, previous_sql: str, diagnosis: dict) -> str:
    prompt = f"""Your previous SQL query ran successfully but returned ZERO rows.
This is likely because the value you used doesn't exactly match what's in the
data. Fix ONLY the mismatched value, keep everything else the same.

ORIGINAL QUESTION: {question}

YOUR PREVIOUS SQL:
{previous_sql}

You filtered on: {diagnosis['column']} = '{diagnosis['attempted_value']}'
But that exact value does not exist. The ACTUAL values in that column include:
{diagnosis['actual_values']}

If one of these actual values is clearly what the question meant (e.g. a
different spelling or naming of the same real-world thing), rewrite the SQL
using the correct value. Output ONLY the corrected SQL query, nothing else.

CORRECTED SQL QUERY:"""
    raw = call_model(prompt, max_tokens=250)
    return clean_sql(raw)


# ---------------------------------------------------------------------------
# Orchestrator: runs the full pipeline end-to-end
# ---------------------------------------------------------------------------
def run_pipeline(question: str, verbose: bool = True, db_path: str = None, on_step=None) -> dict:
    """
    on_step: optional callback(step_name: str, detail: str) -- called after each
    agent finishes, so a UI (like the Streamlit app) can show live progress
    instead of a single static spinner. Purely additive -- if you don't pass
    one, nothing changes from before.
    """
    def report(step, detail=""):
        if on_step:
            on_step(step, detail)

    schema = get_schema_description(db_path) if db_path else get_schema_description()

    if verbose:
        print(f"\n{'=' * 60}\nQUESTION: {question}\n{'=' * 60}")

    # Step 1: Plan
    report("Planning", "Breaking down the question...")
    plan = planner_agent(question, schema)
    if verbose:
        print(f"\n[Planner]\n{plan}")
    report("Planning", plan)

    # Step 2-3: Generate SQL, validate, retry loop
    sql = None
    error_feedback = None
    for attempt in range(1, MAX_RETRIES + 1):
        report("Writing SQL", f"Attempt {attempt}...")
        sql = sql_generator_agent(question, schema, plan, error_feedback)
        if verbose:
            print(f"\n[SQL Generator - attempt {attempt}]\n{sql}")

        report("Validating", sql)
        result = validate_sql(sql, db_path) if db_path else validate_sql(sql)
        if result["valid"]:
            if verbose:
                print(f"\n[Validator] VALID")
            report("Validating", "Valid ✓")
            break
        else:
            error_feedback = result["reason"]
            if verbose:
                print(f"\n[Validator] INVALID: {error_feedback}")
            report("Validating", f"Invalid: {error_feedback} — retrying...")
    else:
        report("Failed", error_feedback)
        return {
            "question": question, "sql": sql, "valid": False,
            "error": error_feedback, "answer": None,
        }

    # Step 4: Execute
    report("Executing", "Running query on the database...")
    try:
        columns, rows = execute_sql(sql, db_path) if db_path else execute_sql(sql)
    except Exception as e:
        report("Failed", str(e))
        return {"question": question, "sql": sql, "valid": True,
                "error": f"Execution failed: {e}", "answer": None}

    if verbose:
        print(f"\n[Execution] {len(rows)} rows returned")
    report("Executing", f"{len(rows)} rows returned")

    # Step 4.5: If we got 0 rows, check whether a filter value just doesn't
    # match the real data (e.g. "Bengaluru" vs the data's "Bangalore"), and
    # give the model ONE chance to self-correct before accepting "no results".
    self_corrected = False
    if len(rows) == 0:
        actual_db_path = db_path if db_path else None
        from validator import DB_PATH as DEFAULT_DB_PATH
        diagnosis = diagnose_empty_result(sql, actual_db_path or DEFAULT_DB_PATH)

        if diagnosis:
            report("Self-correcting", f"'{diagnosis['attempted_value']}' not found — "
                                       f"trying a closer match...")
            if verbose:
                print(f"\n[Reviser] 0 rows returned. Detected likely mismatch: "
                      f"{diagnosis['column']}='{diagnosis['attempted_value']}' "
                      f"not in data. Actual values: {diagnosis['actual_values']}")

            revised_sql = reviser_agent(question, sql, diagnosis)
            revised_validation = validate_sql(revised_sql, db_path) if db_path else validate_sql(revised_sql)

            if revised_validation["valid"]:
                try:
                    revised_columns, revised_rows = (
                        execute_sql(revised_sql, db_path) if db_path else execute_sql(revised_sql)
                    )
                    if len(revised_rows) > 0:
                        if verbose:
                            print(f"\n[Reviser] Self-corrected SQL:\n{revised_sql}")
                            print(f"[Reviser] Now returns {len(revised_rows)} rows")
                        sql, columns, rows = revised_sql, revised_columns, revised_rows
                        self_corrected = True
                        report("Self-correcting", f"Fixed — now {len(revised_rows)} rows")
                except Exception:
                    pass  # revised query failed too -- fall through, keep original 0-row result

    # Step 5: Explain
    report("Explaining", "Writing the final answer...")
    answer = explainer_agent(question, columns, rows)
    if verbose:
        print(f"\n[Explainer]\n{answer}")
    report("Done", answer)

    return {
        "question": question, "sql": sql, "valid": True,
        "error": None, "columns": columns, "rows": rows, "answer": answer,
        "self_corrected": self_corrected,
    }


if __name__ == "__main__":
    # Quick manual test -- requires Ollama running locally
    result = run_pipeline("Who are the top 3 customers by total amount spent?")
    print(f"\n{'=' * 60}\nFINAL ANSWER: {result['answer']}\n{'=' * 60}")