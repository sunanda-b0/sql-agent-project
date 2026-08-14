"""
The Validator agent. It doesn't use AI at all -- it's plain rule-based checking,
which is exactly the point: you NEVER trust an AI-generated SQL query blindly
before it touches a real database. This is the piece that makes the system safe.
"""
import re
import sqlite3
from schema_introspect import get_table_names

DB_PATH = "sql_agent.db .sqlite"

# Anything destructive is blocked outright, no matter what.
FORBIDDEN_KEYWORDS = [
    "DROP", "DELETE", "UPDATE", "INSERT", "ALTER", "TRUNCATE",
    "CREATE", "REPLACE", "ATTACH", "PRAGMA"
]


def validate_sql(sql: str, db_path: str = DB_PATH) -> dict:
    """
    Returns a dict: {"valid": bool, "reason": str or None}
    Checks, in order:
    1. Only a single SELECT statement (blocks destructive commands and SQL injection tricks)
    2. Every table mentioned actually exists in the schema
    3. The query is syntactically valid SQLite (via EXPLAIN, without running it)
    """
    sql_clean = sql.strip().rstrip(";")
    sql_upper = sql_clean.upper()

    # 1. Must start with SELECT
    if not sql_upper.startswith("SELECT"):
        return {"valid": False, "reason": "Only SELECT queries are allowed."}

    # 2. Block forbidden keywords anywhere in the query
    for word in FORBIDDEN_KEYWORDS:
        if re.search(rf"\b{word}\b", sql_upper):
            return {"valid": False, "reason": f"Forbidden keyword detected: {word}"}

    # 3. Block multiple statements (e.g. "SELECT ...; DROP TABLE ...")
    if ";" in sql_clean:
        return {"valid": False, "reason": "Multiple statements are not allowed."}

    # 4. Check referenced tables exist (simple heuristic: look for words after FROM/JOIN)
    # Compared case-INsensitively, because SQLite itself treats table names as
    # case-insensitive (SELECT * FROM CUSTOMER works identically to FROM Customer) --
    # our validator should never be stricter than the database engine it's protecting.
    real_tables_lower = {t.lower() for t in get_table_names(db_path)}
    mentioned = re.findall(r"(?:FROM|JOIN)\s+([a-zA-Z_][a-zA-Z0-9_]*)", sql_clean, re.IGNORECASE)
    for table in mentioned:
        if table.lower() not in real_tables_lower:
            return {"valid": False, "reason": f"Unknown table referenced: '{table}'"}

    # 5. Syntax check using SQLite's own query planner, without executing it
    try:
        conn = sqlite3.connect(db_path)
        cur = conn.cursor()
        cur.execute(f"EXPLAIN {sql_clean}")
        conn.close()
    except sqlite3.Error as e:
        return {"valid": False, "reason": f"SQL syntax error: {e}"}

    return {"valid": True, "reason": None}


def execute_sql(sql: str, db_path: str = DB_PATH):
    """Only call this AFTER validate_sql() has returned valid=True."""
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute(sql)
    columns = [desc[0] for desc in cur.description]
    rows = cur.fetchall()
    conn.close()
    return columns, rows


if __name__ == "__main__":
    # Quick self-test with a few example queries
    tests = [
        "SELECT * FROM customers LIMIT 5",                     # valid
        "DROP TABLE customers",                                 # blocked: forbidden keyword
        "SELECT * FROM fake_table",                              # blocked: unknown table
        "SELECT * FROM customers; DROP TABLE customers",         # blocked: multiple statements
        "SELECT name FROM artistss",                             # blocked: unknown table (typo)
    ]
    for t in tests:
        result = validate_sql(t)
        print(f"{t!r:55} -> {result}")