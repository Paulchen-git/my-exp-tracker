CREATE EXTENSION IF NOT EXISTS timescaledb;  -- must be first

CREATE TABLE IF NOT EXISTS PROJECTS (
    id          SERIAL PRIMARY KEY,
    name        TEXT NOT NULL UNIQUE,
    description TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS SWEEPS (
    id          TEXT PRIMARY KEY,
    project_id  INTEGER NOT NULL REFERENCES PROJECTS(id) ON DELETE CASCADE,
    name        TEXT NOT NULL,
    description TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    config      JSONB,
    status      TEXT NOT NULL CHECK (status IN ('PENDING', 'RUNNING', 'FINISHED', 'FAILED', 'CANCELED'))
);

CREATE TABLE IF NOT EXISTS RUNS (
    id         SERIAL PRIMARY KEY,
    status     TEXT NOT NULL CHECK (status IN ('RUNNING', 'FINISHED', 'FAILED', 'CANCELED')),
    start_time TIMESTAMPTZ NOT NULL,
    end_time   TIMESTAMPTZ,
    config     JSONB,
    name       TEXT NOT NULL,
    project_id INTEGER NOT NULL REFERENCES PROJECTS(id) ON DELETE RESTRICT,
    sweep_id   TEXT REFERENCES SWEEPS(id) ON DELETE SET NULL
);

-- No more id column — you'd never look up a metric by surrogate id anyway.
-- Primary key must include timestamp for hypertable partitioning.
CREATE TABLE IF NOT EXISTS METRICS (
    timestamp   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    run_id      INTEGER NOT NULL REFERENCES RUNS(id) ON DELETE CASCADE,
    metric_name TEXT NOT NULL,
    step        INTEGER NOT NULL,
    value       DOUBLE PRECISION NOT NULL,
    PRIMARY KEY (timestamp, run_id, metric_name)
);

CREATE TABLE IF NOT EXISTS MODELS (
    id         SERIAL PRIMARY KEY,
    run_id     INTEGER NOT NULL UNIQUE REFERENCES RUNS(id) ON DELETE CASCADE,
    model_type TEXT NOT NULL,
    artifact   BYTEA NOT NULL,
    timestamp  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Convert METRICS into a hypertable, partitioned by time
SELECT create_hypertable('metrics', by_range('timestamp', INTERVAL '1 day'));

-- This is still useful for dashboard queries: "give me all loss values for run 42"
CREATE INDEX IF NOT EXISTS idx_metrics_run_id_name ON METRICS(run_id, metric_name);

-- Enable compression on chunks older than 1 hour (tune to your needs)
ALTER TABLE METRICS SET (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'run_id, metric_name',
    timescaledb.compress_orderby   = 'step ASC'
);
SELECT add_compression_policy('metrics', INTERVAL '7 days');