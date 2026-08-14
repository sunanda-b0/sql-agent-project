"""
The ablation study: runs your 8 benchmark questions through BOTH systems --
the full multi-agent pipeline (agents.py) and the naive single-prompt baseline
(baseline.py) -- and reports accuracy for each side by side.

This is the evidence for "was the multi-agent architecture actually worth it?"
Run this AFTER benchmark.py already works (i.e. after you've confirmed the
full pipeline hits high accuracy on its own).

Resilient to individual failures (timeouts, laptop sleep interrupting a
request, etc.) -- one bad question is logged as a FAIL and the run continues,
instead of losing all progress like a crash would. Results are also saved to
ablation_results.json after every question, so even if the whole script gets
interrupted, you don't lose what already completed.
"""
import json
import os

from agents import run_pipeline
from baseline import run_baseline
from benchmark import BENCHMARK, rows_match
from validator import execute_sql

RESULTS_FILE = "ablation_results.json"


def safe_run(fn, *args, **kwargs):
    """Runs fn and never lets it crash the whole script -- returns a dict
    shaped like a normal pipeline result, but marked invalid on any error
    (timeout, connection issue, laptop sleep interruption, etc.)."""
    try:
        return fn(*args, **kwargs)
    except Exception as e:
        return {"valid": False, "rows": None, "error": f"{type(e).__name__}: {e}"}


def save_progress(results):
    with open(RESULTS_FILE, "w") as f:
        json.dump(results, f, indent=2)


def run_ablation():
    full_results = []
    baseline_results = []
    detailed_log = []

    for i, case in enumerate(BENCHMARK, start=1):
        print(f"[{i}/{len(BENCHMARK)}] {case['question']}")
        gold_columns, gold_rows = execute_sql(case["gold_sql"])

        # --- Full multi-agent pipeline (never lets an error kill the run) ---
        full = safe_run(run_pipeline, case["question"], verbose=False)
        full_correct = full.get("valid") and full.get("rows") is not None and \
            rows_match(full["rows"], gold_rows)
        full_results.append(full_correct)

        # --- Naive single-prompt baseline (same safety net) ---
        base = safe_run(run_baseline, case["question"])
        base_correct = base.get("valid") and base.get("rows") is not None and \
            rows_match(base["rows"], gold_rows)
        baseline_results.append(base_correct)

        full_reason = "" if full_correct else f"  [{full.get('error') or 'wrong answer'}]"
        base_reason = "" if base_correct else f"  [{base.get('error') or 'wrong answer'}]"

        print(f"  Full pipeline : {'PASS' if full_correct else 'FAIL'}{full_reason}")
        print(f"  Baseline      : {'PASS' if base_correct else 'FAIL'}{base_reason}")
        print()

        detailed_log.append({
            "question": case["question"], "difficulty": case["difficulty"],
            "full_pipeline_correct": full_correct, "baseline_correct": base_correct,
        })
        save_progress(detailed_log)  # so a crash never loses everything completed so far

    full_acc = sum(full_results) / len(full_results) * 100
    base_acc = sum(baseline_results) / len(baseline_results) * 100

    print("=" * 50)
    print(f"Full multi-agent pipeline accuracy : {full_acc:.1f}% ({sum(full_results)}/{len(full_results)})")
    print(f"Naive single-prompt baseline accuracy: {base_acc:.1f}% ({sum(baseline_results)}/{len(baseline_results)})")
    print("=" * 50)
    print(f"(Full results saved to {RESULTS_FILE})")


if __name__ == "__main__":
    run_ablation()