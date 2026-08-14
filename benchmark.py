"""
Runs a fixed set of questions through the pipeline and checks whether the
returned rows match a hand-written "correct" query. This produces the accuracy
number that goes in your project report -- this is what makes your evaluation
objective instead of "trust me, it works."

Written against the REAL Chinook database (public, well-known sample dataset),
not synthetic data -- table/column names use Chinook's actual PascalCase style
(Customer, CustomerId, FirstName, etc.), not the lowercase style from the
earlier synthetic version of this project.
"""
from agents import run_pipeline
from validator import execute_sql

# Each test case: a plain-English question + the SQL you'd write by hand as the
# "ground truth" answer. Difficulty labeled so you can report accuracy by tier.
BENCHMARK = [
    {
        "difficulty": "easy",
        "question": "How many customers are there?",
        "gold_sql": "SELECT COUNT(*) FROM Customer",
    },
    {
        "difficulty": "easy",
        "question": "List all artist names.",
        "gold_sql": "SELECT Name FROM Artist",
    },
    {
        "difficulty": "medium",
        "question": "What is the total revenue from all invoices?",
        "gold_sql": "SELECT SUM(Total) FROM Invoice",
    },
    {
        "difficulty": "medium",
        "question": "Which country has the most customers?",
        "gold_sql": """SELECT Country, COUNT(*) as cnt FROM Customer
                        GROUP BY Country ORDER BY cnt DESC LIMIT 1""",
    },
    {
        "difficulty": "hard",
        "question": "Who are the top 3 customers by total amount spent?",
        "gold_sql": """SELECT c.FirstName, c.LastName, SUM(i.Total) as spent
                        FROM Customer c JOIN Invoice i ON c.CustomerId = i.CustomerId
                        GROUP BY c.CustomerId ORDER BY spent DESC LIMIT 3""",
    },
    {
        "difficulty": "hard",
        "question": "Which genre has generated the most revenue?",
        "gold_sql": """SELECT g.Name, SUM(il.UnitPrice * il.Quantity) as revenue
                        FROM Genre g
                        JOIN Track t ON g.GenreId = t.GenreId
                        JOIN InvoiceLine il ON t.TrackId = il.TrackId
                        GROUP BY g.GenreId ORDER BY revenue DESC LIMIT 1""",
    },
    {
        "difficulty": "hard",
        "question": "Which artist has released the most albums?",
        "gold_sql": """SELECT ar.Name, COUNT(al.AlbumId) as cnt
                        FROM Artist ar JOIN Album al ON ar.ArtistId = al.ArtistId
                        GROUP BY ar.ArtistId ORDER BY cnt DESC LIMIT 1""",
    },
    {
        "difficulty": "hard",
        "question": "What is the average invoice total per country?",
        "gold_sql": """SELECT BillingCountry, AVG(Total) as avg_total
                        FROM Invoice GROUP BY BillingCountry""",
    },
]


def rows_match(rows_a, rows_b) -> bool:
    """
    Tolerant row comparison: each row is treated as a SET of values, and two rows
    are considered the same answer if one set is a subset of the other -- this way
    an extra column (e.g. an id column the gold query didn't select, or vice versa)
    doesn't break a match on values that both queries agree on. Order of rows and
    columns doesn't matter; only the actual answer content does.
    """
    if len(rows_a) != len(rows_b):
        return False

    def as_tuple(row):
        return row if isinstance(row, (tuple, list)) else (row,)

    def value_set(row):
        return frozenset(str(v) for v in as_tuple(row))

    sets_a = [value_set(r) for r in rows_a]
    sets_b = [value_set(r) for r in rows_b]

    used = [False] * len(sets_a)
    for sb in sets_b:
        matched = False
        for i, sa in enumerate(sets_a):
            if not used[i] and (sb <= sa or sa <= sb):
                used[i] = True
                matched = True
                break
        if not matched:
            return False
    return True


def run_benchmark():
    results = []
    for case in BENCHMARK:
        gold_columns, gold_rows = execute_sql(case["gold_sql"])
        pipeline_result = run_pipeline(case["question"], verbose=False)

        correct = False
        if pipeline_result["valid"] and pipeline_result.get("rows") is not None:
            correct = rows_match(pipeline_result["rows"], gold_rows)

        results.append({
            "question": case["question"],
            "difficulty": case["difficulty"],
            "correct": correct,
            "generated_sql": pipeline_result["sql"],
            "error": pipeline_result["error"],
        })

        status = "PASS" if correct else "FAIL"
        print(f"[{status}] ({case['difficulty']}) {case['question']}")
        if not correct:
            print(f"       Generated: {pipeline_result['sql']}")
            print(f"       Error: {pipeline_result['error']}")

    accuracy = sum(r["correct"] for r in results) / len(results) * 100
    print(f"\nOverall accuracy: {accuracy:.1f}% ({sum(r['correct'] for r in results)}/{len(results)})")

    for level in ["easy", "medium", "hard"]:
        level_results = [r for r in results if r["difficulty"] == level]
        if level_results:
            level_acc = sum(r["correct"] for r in level_results) / len(level_results) * 100
            print(f"  {level}: {level_acc:.1f}% ({sum(r['correct'] for r in level_results)}/{len(level_results)})")

    return results


if __name__ == "__main__":
    run_benchmark()