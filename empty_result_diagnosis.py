"""
Handles the "0 rows returned, but was that actually correct?" problem.

When a query is syntactically valid and executes successfully but returns
NO rows, that's often not because the answer is genuinely empty -- it's
because the AI guessed a filter value (like a city name) that doesn't
exactly match what's actually stored in the data (e.g. "Bengaluru" vs
the data's "Bangalore"). This module detects that situation and looks up
what values actually DO exist, so the AI gets a chance to self-correct.
"""
import re
import sqlite3


def extract_equality_filters(sql: str) -> list:
    """
    Finds simple 'column = 'value'' patterns in a SQL query's WHERE clause.
    Returns a list of (column_name, value) tuples.

    This is a deliberately simple regex-based heuristic, not a full SQL parser --
    it catches the common case (a text column filtered with =) which is exactly
    the case that causes silent 0-row results from a wrong guessed value.
    """
    # Matches: word = 'anything', optionally prefixed with a table alias like c.column
    pattern = r"(?:\w+\.)?(\w+)\s*=\s*'([^']*)'"
    return re.findall(pattern, sql)


def get_distinct_values(column: str, tables: list, db_path: str, limit: int = 15) -> list:
    """
    Tries to find distinct values for `column` by checking each table in
    `tables` until one actually has that column. Returns [] if none do,
    or if something goes wrong (never raises -- this is a "best effort" lookup).
    """
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    for table in tables:
        try:
            cur.execute(f"SELECT DISTINCT {column} FROM {table} LIMIT {limit}")
            values = [row[0] for row in cur.fetchall()]
            if values:
                conn.close()
                return values
        except sqlite3.Error:
            continue  # this table doesn't have that column, try the next one
    conn.close()
    return []


def get_tables_mentioned(sql: str) -> list:
    """Reuses the same simple heuristic validator.py uses to find FROM/JOIN tables."""
    return re.findall(r"(?:FROM|JOIN)\s+([a-zA-Z_][a-zA-Z0-9_]*)", sql, re.IGNORECASE)


def diagnose_empty_result(sql: str, db_path: str) -> dict:
    """
    Main entry point. Given a SQL query that returned 0 rows, figures out
    which filter(s) might be the culprit and what values actually exist.

    Returns: {"column": str, "attempted_value": str, "actual_values": list} or
    {} if no equality filter was found / no correction is possible.
    """
    filters = extract_equality_filters(sql)
    if not filters:
        return {}

    tables = get_tables_mentioned(sql)
    if not tables:
        return {}

    # Check each filtered column -- return the first one where we find a
    # mismatch (the attempted value isn't among the real distinct values).
    for column, attempted_value in filters:
        actual_values = get_distinct_values(column, tables, db_path)
        if actual_values and attempted_value not in actual_values:
            return {
                "column": column,
                "attempted_value": attempted_value,
                "actual_values": actual_values,
            }

    return {}


if __name__ == "__main__":
    # Self-test using a hand-built scenario that mirrors the Bangalore/Bengaluru case
    import os

    test_db = "test_empty_result.db"
    if os.path.exists(test_db):
        os.remove(test_db)

    conn = sqlite3.connect(test_db)
    cur = conn.cursor()
    cur.execute("CREATE TABLE Restaurants (name TEXT, city TEXT)")
    cur.executemany("INSERT INTO Restaurants VALUES (?, ?)", [
        ("Spice Hub", "Bangalore"),
        ("BBQ Nation", "Bangalore"),
        ("Curry Leaf", "Mumbai"),
    ])
    conn.commit()
    conn.close()

    # Simulate the exact failure: AI wrote 'Bengaluru' but data has 'Bangalore'
    bad_sql = "SELECT name FROM Restaurants WHERE city = 'Bengaluru'"
    diagnosis = diagnose_empty_result(bad_sql, test_db)
    print("Diagnosis:", diagnosis)

    assert diagnosis.get("column") == "city"
    assert diagnosis.get("attempted_value") == "Bengaluru"
    assert "Bangalore" in diagnosis.get("actual_values", [])
    print("Self-test PASSED: correctly detected the Bangalore/Bengaluru mismatch")

    # Also test the "no problem" case -- correct value should find no diagnosis needed
    good_sql = "SELECT name FROM Restaurants WHERE city = 'Bangalore'"
    diagnosis2 = diagnose_empty_result(good_sql, test_db)
    print("Diagnosis for correct query:", diagnosis2)
    assert diagnosis2 == {}
    print("Self-test PASSED: correctly found nothing wrong with a valid filter")

    try:
        os.remove(test_db)
    except PermissionError:
        # Windows sometimes holds the file handle a moment longer than Linux/Mac
        # even after conn.close() -- harmless, the actual test already passed above.
        print(f"(Note: could not delete {test_db} immediately -- Windows file "
              f"locking delay, not a real problem. You can delete it manually.)")