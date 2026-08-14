# Multi-Agent Database Query System

Ask a database questions in plain English. A team of five local AI agents plans the query, writes SQL, validates it, self-corrects when needed, and explains the result back to you — no cloud API, runs entirely on your own machine.

```
"Who are the top 3 customers by total amount spent?"
        ↓
   Planner → SQL Generator → Validator → (Reviser if needed) → Explainer
        ↓
"Helena Holý, Richard Cunningham, and Luis Rojas spent the most, in that order."
```

## Results

| Metric | Result |
|---|---|
| Benchmark accuracy (8 questions, easy/medium/hard) | **100%** |
| Ablation study: full pipeline vs. naive single-prompt baseline | **100% vs. 87.5%** |
| Dataset | Real, public [Chinook](https://github.com/lerocha/chinook-database) database (11 tables, 3,500+ tracks, 412 invoices) |

The ablation study shows the baseline failing specifically on the hardest question in the benchmark, due to a hallucinated SQL column reference — one the multi-agent pipeline's Validator catches and recovers from via a retry loop. Full write-up in [`project_report.docx`](./project_report.docx) if included in this repo.

## Why multiple agents, not one prompt?

A single AI call can hallucinate table/column names, or generate SQL that runs successfully but returns the wrong (or an empty) answer. This project treats "generate SQL" as a pipeline with real checkpoints instead of trusting one shot:

- **Planner** — reasons about which tables/joins are needed before writing any SQL
- **SQL Generator** — writes the query
- **Validator** — plain, deterministic Python (not AI) that blocks destructive SQL, unknown tables, and syntax errors before anything executes
- **Reviser** — if a query runs but returns 0 rows, automatically checks what values actually exist and gives the model a chance to self-correct (e.g. catches "Bengaluru" vs. a dataset that stores "Bangalore")
- **Explainer** — turns the raw result into a plain-English answer

## Features

- Runs fully locally via [Ollama](https://ollama.com) — no API key, no per-request cost
- Works on **any dataset**: built-in Chinook database, or upload your own CSV file(s)
- Rule-based safety validation, independent of the language model
- Self-correction for real-world data mismatches (synonyms, alternate spellings)
- Configurable model size (7B for accuracy, 3B for speed) via one environment variable
- Streamlit demo with live, step-by-step agent progress

## Tech stack

Python · Ollama · Qwen2.5-Coder · SQLite · Streamlit · pandas

## Setup

```bash
pip install requests streamlit pandas
```

1. Install [Ollama](https://ollama.com), then pull a model:
   ```bash
   ollama pull qwen2.5-coder:7b
   ```
2. Get the database — either build the included synthetic sample:
   ```bash
   python build_db.py
   ```
   or download the real [Chinook SQLite database](https://github.com/lerocha/chinook-database) and place it in this folder.
3. Run the benchmark:
   ```bash
   python benchmark.py
   ```
4. Launch the demo:
   ```bash
   python -m streamlit run app.py
   ```

## Project structure

| File | Purpose |
|---|---|
| `agents.py` | The 5 agents + orchestration logic |
| `validator.py` | Rule-based SQL safety checks |
| `schema_introspect.py` | Reads the real database schema dynamically |
| `empty_result_diagnosis.py` | Empty-result self-correction logic |
| `csv_loader.py` | Converts uploaded CSVs into a queryable database |
| `benchmark.py` | 8-question evaluation suite |
| `ablation.py` / `baseline.py` | Full pipeline vs. naive baseline comparison |
| `app.py` | Streamlit demo interface |

## Limitations

- Local CPU inference is slower than a cloud API (seconds to under a minute per question, hardware-dependent)
- The empty-result self-correction handles one mismatched value at a time, not multiple ambiguous candidates
- Benchmark is 8 hand-written questions — solid as a proof of concept, not exhaustive