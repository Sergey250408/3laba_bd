"""Apply compatibility schema to the local Docker PostgreSQL database.

Run after:
    docker compose up -d postgres

If PostgreSQL reports global/pg_filenode.map or Input/output error,
run instead:
    .\reset_docker_postgres.ps1
"""

from pathlib import Path
import os
import sys

import psycopg2
from dotenv import load_dotenv

load_dotenv(override=True)

config = {
    "host": os.getenv("POSTGRESQL_HOST", "localhost"),
    "port": int(os.getenv("POSTGRESQL_PORT", "5433")),
    "dbname": os.getenv("POSTGRESQL_DB", "demo"),
    "user": os.getenv("POSTGRESQL_USER", "lab_user"),
    "password": os.getenv("POSTGRESQL_PASSWORD", "lab_password"),
    "connect_timeout": int(os.getenv("POSTGRESQL_CONNECT_TIMEOUT", "10")),
}

sql_path = Path("initdb") / "02_compatibility_schema.sql"
if not sql_path.exists():
    raise FileNotFoundError(f"Не найден SQL-файл: {sql_path}")

compat_sql = sql_path.read_text(encoding="utf-8")

try:
    with psycopg2.connect(**config) as conn:
        conn.autocommit = True
        with conn.cursor() as cur:
            cur.execute(compat_sql)
except psycopg2.OperationalError as exc:
    print("Не удалось подключиться к PostgreSQL.", file=sys.stderr)
    print(str(exc), file=sys.stderr)
    print("\nЧто сделать:", file=sys.stderr)
    print("1. docker compose up -d postgres", file=sys.stderr)
    print("2. Если есть global/pg_filenode.map/Input/output error: .\\reset_docker_postgres.ps1", file=sys.stderr)
    raise SystemExit(2)

print("OK: схема bookings и представления aircrafts/airports созданы.")
