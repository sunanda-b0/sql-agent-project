"""
The "baseline" system for your ablation study: ONE single prompt that tries to
go directly from question to SQL, with no Planner, no Validator, no retry loop,
and no Explainer. This exists purely to run the SAME benchmark against it and
compare accuracy -- proving (or disproving) that the multi-agent architecture
is actually worth the added complexity, with real numbers instead of intuition.

This deliberately reuses call_model() and clean_sql() from agents.py so the
comparison is fair -- same model, same schema info, same SQL-cleaning logic.
The only thing that changes is: no planning step, no safety validation, no
self-correction, no execution-and-explain step. Just one shot, straight to SQL.
"""
from agents import call_model, clean_sql
from schema_introspect import get_schema_description
from validator import execute_sql


def baseline_generate_sql(question: str, schema: str) -> str:
    """One single prompt, no planning, no retries -- this is the 'naive' approach."""
    prompt = f"""You are a SQL generator. Write ONE valid SQLite SELECT query that
answers the question, using only the tables/columns in the schema below.
Output ONLY the SQL query, nothing else -- no explanation, no markdown formatting.

DATABASE SCHEMA:
{schema}

QUESTION: {question}

SQL QUERY:"""
    raw = call_model(prompt)
    return clean_sql(raw)


def run_baseline(question: str) -> dict:
    """
    Mirrors the shape of agents.run_pipeline()'s return value, so benchmark
    comparison code can treat both systems identically. Critically: NO
    validation step. Whatever SQL comes out gets executed directly -- this is
    what "no safety net" actually looks like, on purpose, for the comparison.
    """
    schema = get_schema_description()
    sql = baseline_generate_sql(question, schema)

    try:
        columns, rows = execute_sql(sql)
        return {"question": question, "sql": sql, "valid": True,
                "error": None, "columns": columns, "rows": rows}
    except Exception as e:
        # No retry, no self-correction -- if it's broken, it just fails.
        return {"question": question, "sql": sql, "valid": False,
                "error": f"Execution failed: {e}", "rows": None}


if __name__ == "__main__":
    result = run_baseline("Who are the top 3 customers by total amount spent?")
    print(f"SQL: {result['sql']}")
    print(f"Error: {result['error']}")
    print(f"Rows: {result.get('rows')}")