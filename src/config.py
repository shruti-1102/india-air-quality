"""Central configuration loader.

Reads settings and secrets from your local `.env` file (or from GitHub
Actions environment variables when running in the cloud).
"""

import os
from pathlib import Path

from dotenv import load_dotenv

# Always find `.env` in the project root folder, no matter where you run Python from.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")

DEFAULT_CPCB_RESOURCE_ID = "3b01bcb8-0b14-4abf-b6f2-c1bfd384ba69"
DATA_GOV_API_BASE = "https://api.data.gov.in/resource"

DATA_GOV_API_KEY = os.getenv("DATA_GOV_API_KEY", "").strip()
CPCB_RESOURCE_ID = os.getenv("CPCB_RESOURCE_ID", DEFAULT_CPCB_RESOURCE_ID).strip() or DEFAULT_CPCB_RESOURCE_ID
DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
DATABASE_URL_UNPOOLED = os.getenv("DATABASE_URL_UNPOOLED", "").strip()


def require_api_key() -> str:
    """Return the data.gov.in API key or raise a clear error if missing."""
    if not DATA_GOV_API_KEY or DATA_GOV_API_KEY == "your_data_gov_api_key_here":
        raise ValueError(
            "DATA_GOV_API_KEY is missing. "
            "Open your local .env file and paste your free key from https://data.gov.in/"
        )
    return DATA_GOV_API_KEY


def require_database_url(direct: bool = False) -> str:
    """Return a Neon PostgreSQL connection string.

    Args:
        direct: When True, prefers DATABASE_URL_UNPOOLED (best for creating/
            altering tables in schema.sql). Falls back to DATABASE_URL only if
            the direct URL isn't set.
    """
    if direct:
        url = DATABASE_URL_UNPOOLED or DATABASE_URL
        if not url:
            raise ValueError(
                "DATABASE_URL_UNPOOLED (or DATABASE_URL) is missing. "
                "Add your Neon connection strings to your local .env file."
            )
        return url

    if not DATABASE_URL:
        raise ValueError(
            "DATABASE_URL is missing. "
            "Add your Neon pooled connection string to your local .env file."
        )
    return DATABASE_URL
