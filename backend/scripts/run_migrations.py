"""
One-shot migration runner for Render free tier.

Tracks applied migrations in a `_migration` table so each SQL file runs
exactly once across deploys.
"""
import os
import sys
import pathlib
import psycopg2

HERE = pathlib.Path(__file__).resolve().parent
MIGRATIONS_DIR = HERE.parent / "alembic"


def get_db_url() -> str:
    url = os.getenv("DATABASE_URL", "")
    if not url:
        sys.exit("DATABASE_URL env var is required.")
    # psycopg2 wants plain postgresql:// (no +psycopg2)
    if url.startswith("postgresql+psycopg2://"):
        url = url.replace("postgresql+psycopg2://", "postgresql://", 1)
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql://", 1)
    return url


def ensure_tracking_table(cur) -> None:
    cur.execute("""
        CREATE TABLE IF NOT EXISTS _migration (
            filename   TEXT PRIMARY KEY,
            applied_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
    """)


def already_applied(cur, filename: str) -> bool:
    cur.execute("SELECT 1 FROM _migration WHERE filename = %s", (filename,))
    return cur.fetchone() is not None


def mark_applied(cur, filename: str) -> None:
    cur.execute("INSERT INTO _migration (filename) VALUES (%s)", (filename,))


def run() -> None:
    files = sorted(MIGRATIONS_DIR.glob("*.sql"))
    if not files:
        sys.exit(f"No migration files found in {MIGRATIONS_DIR}")

    print(f"Found {len(files)} migration file(s)")
    conn = psycopg2.connect(get_db_url())
    conn.autocommit = True
    try:
        with conn.cursor() as cur:
            ensure_tracking_table(cur)
            for f in files:
                if already_applied(cur, f.name):
                    print(f"  ⏭  {f.name} (already applied)")
                    continue
                print(f"  →  {f.name}")
                cur.execute(f.read_text())
                mark_applied(cur, f.name)
        print("✅ Migrations complete")
    finally:
        conn.close()


if __name__ == "__main__":
    run()
