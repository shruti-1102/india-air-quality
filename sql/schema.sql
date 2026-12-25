-- Blueprint for storing cleaned CPCB air quality readings in Neon PostgreSQL.
-- Safe to run multiple times because of IF NOT EXISTS.

CREATE TABLE IF NOT EXISTS air_quality_readings (
    id BIGSERIAL PRIMARY KEY,
    country TEXT NOT NULL DEFAULT 'India',
    state TEXT NOT NULL,
    city TEXT NOT NULL,
    station TEXT NOT NULL,
    last_update TIMESTAMPTZ NOT NULL,
    latitude DOUBLE PRECISION,
    longitude DOUBLE PRECISION,
    pollutant_id TEXT NOT NULL,
    min_value DOUBLE PRECISION,
    max_value DOUBLE PRECISION,
    avg_value DOUBLE PRECISION,
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    -- Prevents duplicate rows when the pipeline runs more than once for the same hour.
    CONSTRAINT uq_station_pollutant_time UNIQUE (station, pollutant_id, last_update)
);

-- Indexes make Streamlit filters and trend charts stay fast as data grows.
CREATE INDEX IF NOT EXISTS idx_aqi_last_update
    ON air_quality_readings (last_update DESC);

CREATE INDEX IF NOT EXISTS idx_aqi_state_city
    ON air_quality_readings (state, city);

CREATE INDEX IF NOT EXISTS idx_aqi_pollutant_time
    ON air_quality_readings (pollutant_id, last_update DESC);
