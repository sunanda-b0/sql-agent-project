"""
Reads the SQLite database's structure (tables, columns, foreign keys) and turns it
into a plain-text description. This text gets fed into every AI agent's prompt so
the model always knows exactly what tables/columns actually exist -- this is what
stops it from hallucinating a column name that doesn't exist.
"""
import sqlite3

DB_PATH = "sql_agent.db .sqlite"


def get_schema_description(db_path: str = DB_PATH) -> str:
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()

    # Get all table names
    cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
    tables = [row[0] for row in cur.fetchall()]

    lines = []
    for table in tables:
        # Column info: cid, name, type, notnull, default, pk
        cur.execute(f"PRAGMA table_info({table})")
        columns = cur.fetchall()
        col_descriptions = [f"{col[1]} ({col[2]})" for col in columns]

        # Foreign key info
        cur.execute(f"PRAGMA foreign_key_list({table})")
        fks = cur.fetchall()
        fk_descriptions = [f"{fk[3]} -> {fk[2]}.{fk[4]}" for fk in fks]

        lines.append(f"TABLE {table}:")
        lines.append(f"  columns: {', '.join(col_descriptions)}")
        if fk_descriptions:
            lines.append(f"  foreign keys: {', '.join(fk_descriptions)}")
        lines.append("")

    conn.close()
    return "\n".join(lines)


def get_table_names(db_path: str = DB_PATH) -> set:
    """Used by the Validator agent to check the model didn't invent a table name."""
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
    names = {row[0] for row in cur.fetchall()}
    conn.close()
    return names


if __name__ == "__main__":
    print(get_schema_description())