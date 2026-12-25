"""Database helpers for storing and reading CPCB data in Neon PostgreSQL.

Connection rule used here:
- Direct (unpooled) URL -> creating/updating tables (`sql/schema.sql`)
- Pooled URL            -> normal inserts, updates, and dashboard reads
"""

from typing import Any

import pandas as pd
import psycopg

from src.config import PROJECT_ROOT, require_database_url

SCHEMA_PATH = PROJECT_ROOT / "sql" / "schema.sql"

INSERT_COLUMNS = [
    "country",
    "state",
    "city",
    "station",
    "last_update",
    "latitude",
    "longitude",
    "pollutant_id",
    "min_value",
    "max_value",
    "avg_value",
]

INSERT_SQL_HEADER = """
INSERT INTO air_quality_readings (
    country,
    state,
    city,
    station,
    last_update,
    latitude,
    longitude,
    pollutant_id,
    min_value,
    max_value,
    avg_value
)
VALUES
"""

UPSERT_SQL_FOOTER = """
ON CONFLICT (station, pollutant_id, last_update)
DO UPDATE SET
    country = EXCLUDED.country,
    state = EXCLUDED.state,
    city = EXCLUDED.city,
    latitude = EXCLUDED.latitude,
    longitude = EXCLUDED.longitude,
    min_value = EXCLUDED.min_value,
    max_value = EXCLUDED.max_value,
    avg_value = EXCLUDED.avg_value,
    ingested_at = NOW();
"""

BATCH_SIZE = 500


def _to_db_value(value: Any) -> Any:
    """Convert pandas missing/timestamp values into plain Python types for Postgres."""
    if pd.isna(value):
        return None
    if isinstance(value, pd.Timestamp):
        return value.to_pydatetime()
    return value


def init_schema() -> None:
    """Create the table and indexes using the direct (unpooled) Neon connection."""
    schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
    db_url = require_database_url(direct=True)

    with psycopg.connect(db_url, connect_timeout=15) as conn:
        with conn.cursor() as cur:
            cur.execute(schema_sql)
        conn.commit()
    print("Database schema is ready (air_quality_readings).")


def upsert_readings(df: pd.DataFrame) -> int:
    """Insert or update cleaned readings in Neon using the pooled connection.

    Returns:
        Number of cleaned rows sent to PostgreSQL.
    """
    if df.empty:
        print("No cleaned rows to write.")
        return 0

    rows = [
        tuple(_to_db_value(val) for val in row)
        for row in df[INSERT_COLUMNS].itertuples(index=False, name=None)
    ]

    db_url = require_database_url(direct=False)
    row_placeholders = "(" + ", ".join(["%s"] * len(INSERT_COLUMNS)) + ")"

    with psycopg.connect(db_url, connect_timeout=15) as conn:
        with conn.cursor() as cur:
            # Send rows in batches of 500 so inserts finish in seconds over the internet.
            for start in range(0, len(rows), BATCH_SIZE):
                batch = rows[start : start + BATCH_SIZE]
                values_sql = ", ".join([row_placeholders] * len(batch))
                query = f"{INSERT_SQL_HEADER}{values_sql}{UPSERT_SQL_FOOTER}"
                flat_params = [value for row in batch for value in row]
                cur.execute(query, flat_params)
        conn.commit()

    print(f"Upserted {len(rows)} rows into Neon PostgreSQL.")
    return len(rows)


def get_table_summary() -> dict[str, Any]:
    """Return quick row count and timestamp range from Neon."""
    db_url = require_database_url(direct=False)
    query = """
        SELECT
            COUNT(*) AS total_rows,
            COUNT(DISTINCT station) AS total_stations,
            COUNT(DISTINCT city) AS total_cities,
            MIN(last_update) AS earliest_reading,
            MAX(last_update) AS latest_reading
        FROM air_quality_readings;
    """
    with psycopg.connect(db_url, connect_timeout=15) as conn:
        with conn.cursor() as cur:
            cur.execute(query)
            row = cur.fetchone()

    return {
        "total_rows": row[0],
        "total_stations": row[1],
        "total_cities": row[2],
        "earliest_reading": row[3],
        "latest_reading": row[4],
    }
