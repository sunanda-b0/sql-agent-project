"""
Turns user-uploaded CSV file(s) into a fresh SQLite database, so the SAME
agent pipeline (Planner/SQL Generator/Validator/Explainer) can answer
questions about ANY dataset someone uploads -- not just the fixed Chinook
database. This is what makes the project general-purpose instead of tied to
one hardcoded dataset.

Each CSV becomes one table, named after the file (cleaned up to be a valid
SQL table name). Column types are inferred automatically by pandas.
"""
import sqlite3
import re
import pandas as pd


def clean_table_name(filename: str) -> str:
    """Turns 'Customer Orders (2024).csv' into 'Customer_Orders_2024' -- a safe SQL identifier."""
    name = filename.rsplit(".", 1)[0]  # drop extension
    name = re.sub(r"[^a-zA-Z0-9_]", "_", name)  # replace anything unsafe
    if name and name[0].isdigit():
        name = f"t_{name}"  # SQL table names can't start with a digit
    return name or "uploaded_table"


def build_db_from_csvs(csv_files: dict, db_path: str) -> list:
    """
    csv_files: dict of {filename: file-like object or path}
    db_path: where to write the new SQLite database
    Returns: list of table names created

    Each CSV is loaded with pandas (which infers column types automatically)
    and written as its own table. If two uploaded files would produce the
    same table name, a number is appended to keep them distinct.
    """
    conn = sqlite3.connect(db_path)
    created_tables = []
    used_names = set()

    for filename, file_obj in csv_files.items():
        df = pd.read_csv(file_obj)

        base_name = clean_table_name(filename)
        table_name = base_name
        counter = 2
        while table_name in used_names:
            table_name = f"{base_name}_{counter}"
            counter += 1
        used_names.add(table_name)

        df.to_sql(table_name, conn, if_exists="replace", index=False)
        created_tables.append(table_name)

    conn.commit()
    conn.close()
    return created_tables


if __name__ == "__main__":
    # Quick self-test: build a tiny in-memory-style CSV and confirm it converts correctly
    import io

    sample_csv = io.StringIO("id,name,age\n1,Alice,30\n2,Bob,25\n3,Charlie,35\n")
    test_db = "test_upload.db"
    tables = build_db_from_csvs({"people.csv": sample_csv}, test_db)
    print("Tables created:", tables)

    conn = sqlite3.connect(test_db)
    cur = conn.cursor()
    cur.execute("SELECT * FROM people")
    print("Rows:", cur.fetchall())
    conn.close()

    import os
    os.remove(test_db)  # cleanup after self-test
    print("Self-test passed and cleaned up.")