# India Air Quality Pipeline

A beginner-friendly data pipeline that fetches real-time Indian air quality readings from **CPCB (data.gov.in)**, cleans them with **Python**, stores them in **Neon PostgreSQL**, displays them in a **Streamlit** dashboard, and updates daily using **GitHub Actions**.

## Project Flow

`data.gov.in API` → `Python (fetch & clean)` → `Neon PostgreSQL` → `Streamlit Dashboard`

(Automated daily with GitHub Actions at **08:00 AM IST / 02:30 UTC**.)

## Project Files

- `.gitignore` — Keeps `.env`, `.venv/`, `.neon`, and cache files out of Git.
- `.env.example` — Safe template showing required environment variable names.
- `requirements.txt` — Python dependencies.
- `src/config.py` — Loads `.env` / environment variables safely.
- `src/fetch.py` — Downloads paginated CPCB records from `data.gov.in`.
- `src/clean.py` — Cleans text, dates (IST), numbers, missing values, and duplicates with `pandas`.
- `sql/schema.sql` — Creates the `air_quality_readings` table, uniqueness constraint, and indexes.
- `src/db.py` — Runs schema setup (direct URL) and batch upserts (pooled URL) in Neon.
- `src/pipeline.py` — Runs the full pipeline: Fetch → Clean → Schema → Store.
- `app.py` — Interactive Streamlit dashboard (KPIs, top cities chart, station map, trends, CSV download).
- `.github/workflows/daily_ingest.yml` — Runs `src/pipeline.py` daily via GitHub Actions.

## Local Setup & Commands

1. Activate the virtual environment:
   ```bash
   source .venv/bin/activate
   ```
2. Install dependencies (if starting fresh):
   ```bash
   pip install -r requirements.txt
   ```
3. Copy `.env.example` to `.env` and fill in your real values:
   - `DATA_GOV_API_KEY` — from your account on [data.gov.in](https://data.gov.in/)
   - `DATABASE_URL` — Neon **pooled** connection string (hostname contains `-pooler`)
   - `DATABASE_URL_UNPOOLED` — Neon **direct** connection string (no `-pooler`)
4. Run the pipeline manually:
   ```bash
   python -m src.pipeline
   ```
5. Launch the Streamlit dashboard:
   ```bash
   streamlit run app.py
   ```

## Daily Automation (GitHub Actions)

1. Push this project to a GitHub repository (confirm `.env` does **not** appear in `git status`).
2. In your GitHub repo, go to **Settings → Secrets and variables → Actions → New repository secret**.
3. Add these **3 secrets** (exact names):
   - `DATA_GOV_API_KEY`
   - `DATABASE_URL`
   - `DATABASE_URL_UNPOOLED`
4. Open the **Actions** tab → **Daily India Air Quality Ingest** → click **Run workflow** to test it once right away. After that, it will run automatically every day at **08:00 AM IST**.

## Keeping Secrets Safe

- **Never** commit `.env` to Git.
- Always share `.env.example` instead.
- If a key or password is ever accidentally pasted or committed, rotate/regenerate it immediately in data.gov.in or Neon.
