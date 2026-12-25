"""Run the full India air quality pipeline: Fetch -> Clean -> Store in Neon.

Usage:
    python -m src.pipeline
"""

from src.clean import clean_cpcb_records
from src.db import get_table_summary, init_schema, upsert_readings
from src.fetch import fetch_cpcb_records


def run_pipeline() -> None:
    """Execute one full end-to-end ingestion run."""
    print("Step 1/3: Fetching live CPCB data from data.gov.in...")
    raw_records = fetch_cpcb_records()

    print("\nStep 2/3: Cleaning records with pandas...")
    clean_df = clean_cpcb_records(raw_records)

    if clean_df.empty:
        raise RuntimeError("No valid records remained after cleaning; aborting database write.")

    print("Step 3/3: Ensuring schema exists and saving to Neon PostgreSQL...")
    init_schema()
    upsert_readings(clean_df)

    summary = get_table_summary()
    print("\n--- Neon Database Summary ---")
    print(f"Total rows stored:     {summary['total_rows']}")
    print(f"Distinct cities:       {summary['total_cities']}")
    print(f"Distinct stations:     {summary['total_stations']}")
    print(f"Earliest reading:      {summary['earliest_reading']}")
    print(f"Latest reading:        {summary['latest_reading']}")
    print("-----------------------------")


if __name__ == "__main__":
    run_pipeline()
