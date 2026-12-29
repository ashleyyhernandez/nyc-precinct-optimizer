"""
build_database.py

Loads the cleaned NYPD complaint CSV into a local SQLite database.
Run this once before executing queries.sql or launching the dashboard.

Usage:
    python scripts/build_database.py
"""

import os
import sqlite3
import pandas as pd

# Paths — relative to project root so this works anywhere after clone
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CSV_PATH = os.path.join(PROJECT_ROOT, "data", "nypd_complaints_clean.csv")
DB_PATH = os.path.join(PROJECT_ROOT, "data", "nypd.db")


def build():
    print(f"Loading CSV from {CSV_PATH}...")
    df = pd.read_csv(CSV_PATH, parse_dates=["cmplnt_fr_dt", "rpt_dt"],
                     low_memory=False)
    print(f"  {len(df):,} rows loaded")

    print(f"\nWriting to SQLite at {DB_PATH}...")
    conn = sqlite3.connect(DB_PATH)

    # Main complaints table
    df.to_sql("complaints", conn, if_exists="replace", index=False)

    # Index the columns we'll filter and join on most — speeds queries up
    # without these, window functions on 578k rows get sluggish
    cur = conn.cursor()
    cur.execute("CREATE INDEX IF NOT EXISTS idx_precinct ON complaints(addr_pct_cd)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_borough ON complaints(boro_nm)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_date ON complaints(rpt_dt)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_theme ON complaints(crime_theme)")
    conn.commit()

    # Quick sanity check — list tables and row counts
    print("\nDatabase contents:")
    for (name,) in cur.execute(
        "SELECT name FROM sqlite_master WHERE type='table'"
    ).fetchall():
        (count,) = cur.execute(f"SELECT COUNT(*) FROM {name}").fetchone()
        print(f"  {name}: {count:,} rows")

    conn.close()
    print("\nDatabase ready.")


if __name__ == "__main__":
    build()
