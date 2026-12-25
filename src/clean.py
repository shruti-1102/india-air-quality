"""Clean raw CPCB air quality records using pandas.

Run directly to fetch live data, clean it, and inspect the result:
    python -m src.clean
"""

from typing import Any

import pandas as pd

EXPECTED_COLUMNS = [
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

TEXT_COLUMNS = ["country", "state", "city", "station", "pollutant_id"]
NUMERIC_COLUMNS = ["latitude", "longitude", "min_value", "max_value", "avg_value"]
POLLUTANT_COLUMNS = ["min_value", "max_value", "avg_value"]
MISSING_TOKENS = {"", "na", "n/a", "null", "none", "nan", "-"}


def _clean_text_series(series: pd.Series, replace_underscores: bool = False) -> pd.Series:
    """Trim whitespace and convert placeholder text like 'NA' into real nulls."""
    cleaned = series.astype("string").str.strip()
    if replace_underscores:
        cleaned = cleaned.str.replace("_", " ", regex=False)
    cleaned = cleaned.str.replace(r"\s+", " ", regex=True)
    is_missing = cleaned.str.lower().isin(MISSING_TOKENS)
    return cleaned.mask(is_missing, pd.NA)


def _parse_ist_timestamps(series: pd.Series) -> pd.Series:
    """Parse CPCB timestamps (Indian day-first format) as timezone-aware IST."""
    raw = series.astype("string").str.strip()

    # Exact format first (fast and unambiguous for '25-12-2026 22:00:00')
    parsed = pd.to_datetime(raw, format="%d-%m-%Y %H:%M:%S", errors="coerce")

    # Fallback for any rows with a slightly different date layout
    unparsed_mask = parsed.isna() & raw.notna()
    if unparsed_mask.any():
        fallback = pd.to_datetime(raw[unparsed_mask], dayfirst=True, errors="coerce")
        parsed.loc[unparsed_mask] = fallback

    # Attach India Standard Time so PostgreSQL stores the exact moment in time.
    return parsed.dt.tz_localize("Asia/Kolkata", ambiguous="NaT", nonexistent="NaT")


def clean_cpcb_records(records: list[dict[str, Any]], verbose: bool = True) -> pd.DataFrame:
    """Turn raw data.gov.in JSON records into a clean, typed DataFrame.

    Args:
        records: List of raw dictionaries returned by `fetch_cpcb_records()`.
        verbose: If True, prints a beginner-friendly summary of what was cleaned.

    Returns:
        Cleaned pandas DataFrame ready to save to PostgreSQL.
    """
    if not records:
        return pd.DataFrame(columns=EXPECTED_COLUMNS)

    df = pd.DataFrame(records)
    raw_count = len(df)

    # Normalize column names
    df.columns = [str(col).strip().lower() for col in df.columns]

    missing_cols = [col for col in EXPECTED_COLUMNS if col not in df.columns]
    if missing_cols:
        raise ValueError(f"API response is missing expected columns: {missing_cols}")

    df = df[EXPECTED_COLUMNS].copy()

    # 1. Clean text columns (also turn 'Uttar_Pradesh' into 'Uttar Pradesh')
    for col in TEXT_COLUMNS:
        df[col] = _clean_text_series(df[col], replace_underscores=(col in ("state", "city")))

    # Keep pollutant names consistent (e.g., PM2.5, PM10, NO2)
    df["pollutant_id"] = df["pollutant_id"].str.upper()

    # Default country to India when blank
    df["country"] = df["country"].fillna("India")

    # 2. Parse timestamps as India Standard Time (IST)
    df["last_update"] = _parse_ist_timestamps(df["last_update"])

    # 3. Convert text numbers like "99" or "26.146529" into real numeric values
    for col in NUMERIC_COLUMNS:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    # 4. Fix impossible values
    df.loc[~df["latitude"].between(-90, 90), "latitude"] = pd.NA
    df.loc[~df["longitude"].between(-180, 180), "longitude"] = pd.NA
    for col in POLLUTANT_COLUMNS:
        df.loc[df[col] < 0, col] = pd.NA

    # 5. Drop rows missing essential identity fields or timestamp
    before_key_drop = len(df)
    df = df.dropna(subset=["state", "city", "station", "pollutant_id", "last_update"])
    dropped_missing_keys = before_key_drop - len(df)

    # 6. Drop rows where min, max, and avg are all empty (nothing to measure)
    before_val_drop = len(df)
    df = df.dropna(subset=POLLUTANT_COLUMNS, how="all")
    dropped_empty_values = before_val_drop - len(df)

    # 7. Drop duplicate readings for the same station + pollutant + timestamp
    before_dedup = len(df)
    df = df.drop_duplicates(subset=["station", "pollutant_id", "last_update"], keep="last")
    dropped_duplicates = before_dedup - len(df)

    # 8. Sort cleanly
    df = df.sort_values(
        by=["last_update", "state", "city", "station", "pollutant_id"],
        ascending=[False, True, True, True, True],
    ).reset_index(drop=True)

    if verbose:
        print("\n--- Cleaning Summary ---")
        print(f"Raw records in:                {raw_count}")
        print(f"Dropped (missing key/date):    {dropped_missing_keys}")
        print(f"Dropped (all values empty):    {dropped_empty_values}")
        print(f"Dropped (duplicates):          {dropped_duplicates}")
        print(f"Clean records out:             {len(df)}")
        if not df.empty:
            print(f"States / UTs:                  {df['state'].nunique()}")
            print(f"Cities:                        {df['city'].nunique()}")
            print(f"Stations:                      {df['station'].nunique()}")
            print(f"Pollutants:                    {sorted(df['pollutant_id'].unique().tolist())}")
            print(f"Latest reading (IST):          {df['last_update'].max()}")
        print("------------------------\n")

    return df


if __name__ == "__main__":
    from src.fetch import fetch_cpcb_records

    print("Testing Stage 3: fetching live CPCB data and cleaning it...")
    raw_records = fetch_cpcb_records()
    clean_df = clean_cpcb_records(raw_records)

    print("Column types:")
    print(clean_df.dtypes)
    print("\nMissing values per column:")
    print(clean_df.isna().sum())
    print("\nFirst 5 cleaned rows:")
    print(clean_df.head(5).to_string(index=False))
