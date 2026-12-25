"""Fetch real-time CPCB air quality readings from data.gov.in.

Run directly to test fetching a small sample:
    python -m src.fetch
"""

import json
import time
from typing import Any

import requests

from src.config import CPCB_RESOURCE_ID, DATA_GOV_API_BASE, require_api_key

PAGE_SIZE = 1000
REQUEST_TIMEOUT = (10, 60)  # (connect timeout, read timeout) in seconds
MAX_RETRIES = 3
DEFAULT_HEADERS = {
    "User-Agent": "india-air-quality-pipeline/1.0",
    "Accept": "application/json",
}


def _fetch_page(
    session: requests.Session,
    api_key: str,
    resource_id: str,
    offset: int,
    limit: int,
) -> dict[str, Any]:
    """Download one page of records from data.gov.in with basic retries."""
    url = f"{DATA_GOV_API_BASE}/{resource_id}"
    params = {
        "api-key": api_key,
        "format": "json",
        "offset": offset,
        "limit": limit,
    }

    last_error: Exception | None = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            response = session.get(url, params=params, timeout=REQUEST_TIMEOUT)

            # Give beginner-friendly messages without ever printing the API key.
            if response.status_code in (401, 403):
                raise RuntimeError(
                    f"data.gov.in rejected the API key (HTTP {response.status_code}). "
                    "Double-check DATA_GOV_API_KEY in your .env file."
                )

            if response.status_code in (429, 500, 502, 503, 504):
                raise requests.HTTPError(
                    f"Temporary server error from data.gov.in (HTTP {response.status_code})"
                )

            response.raise_for_status()
            return response.json()

        except (requests.RequestException, ValueError) as exc:
            # Strip URLs/keys by reporting only a safe message.
            last_error = RuntimeError(f"Request attempt {attempt}/{MAX_RETRIES} failed: {type(exc).__name__}")
            if attempt < MAX_RETRIES:
                wait_seconds = 2 ** attempt
                print(f"  Temporary issue (attempt {attempt}/{MAX_RETRIES}). Retrying in {wait_seconds}s...")
                time.sleep(wait_seconds)

    raise last_error or RuntimeError("Failed to fetch data from data.gov.in.")


def fetch_cpcb_records(
    limit_per_page: int = PAGE_SIZE,
    max_records: int | None = None,
    resource_id: str = CPCB_RESOURCE_ID,
) -> list[dict[str, Any]]:
    """Fetch CPCB air quality records across all pages.

    Args:
        limit_per_page: How many rows to ask for per API request (max 1000).
        max_records: Optional cap for quick tests (None = fetch everything).
        resource_id: data.gov.in dataset resource ID.

    Returns:
        A list of raw record dictionaries returned by the API.
    """
    api_key = require_api_key()
    all_records: list[dict[str, Any]] = []
    offset = 0
    total_available: int | None = None

    with requests.Session() as session:
        session.headers.update(DEFAULT_HEADERS)
        while True:
            page_limit = limit_per_page
            if max_records is not None:
                remaining = max_records - len(all_records)
                if remaining <= 0:
                    break
                page_limit = min(page_limit, remaining)

            payload = _fetch_page(
                session=session,
                api_key=api_key,
                resource_id=resource_id,
                offset=offset,
                limit=page_limit,
            )

            records = payload.get("records", [])
            if total_available is None and payload.get("total") is not None:
                total_available = int(payload["total"])
                print(f"API reports {total_available} total records available.")

            if not records:
                break

            all_records.extend(records)
            offset += len(records)
            print(f"  Fetched {len(all_records)} records so far...")

            if total_available is not None and offset >= total_available:
                break
            if len(records) < page_limit:
                break

    print(f"Done! Downloaded {len(all_records)} raw CPCB records.")
    return all_records


if __name__ == "__main__":
    print("Testing Stage 2: fetching a 5-record sample from data.gov.in...")
    sample = fetch_cpcb_records(limit_per_page=5, max_records=5)

    if sample:
        print("\nFields in each record:")
        print(list(sample[0].keys()))
        print("\nFirst 2 raw records:")
        print(json.dumps(sample[:2], indent=2))
    else:
        print("No records were returned.")
