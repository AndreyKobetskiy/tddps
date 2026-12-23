\getenv dataset_password TDDPS_DATASET_PASSWORD
BEGIN;
SELECT 'CREATE ROLE tddps_dataset LOGIN' WHERE NOT EXISTS
    (SELECT FROM pg_roles WHERE rolname = 'tddps_dataset') \gexec
ALTER ROLE tddps_dataset PASSWORD :'dataset_password';
CREATE SCHEMA IF NOT EXISTS raw;
CREATE SCHEMA IF NOT EXISTS truth;
CREATE TABLE IF NOT EXISTS raw.datasets (
    dataset_id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT now(),
    steps integer NOT NULL CHECK (steps > 0),
    parameters jsonb NOT NULL
);
CREATE TABLE IF NOT EXISTS raw.samples (
    dataset_id uuid REFERENCES raw.datasets,
    seq integer NOT NULL,
    machine_id integer NOT NULL,
    model_time_ms bigint NOT NULL,
    readings jsonb NOT NULL,
    PRIMARY KEY (dataset_id, seq, machine_id)
);
CREATE TABLE IF NOT EXISTS truth.samples (
    dataset_id uuid,
    seq integer,
    machine_id integer,
    annotations jsonb NOT NULL,
    PRIMARY KEY (dataset_id, seq, machine_id),
    FOREIGN KEY (dataset_id, seq, machine_id) REFERENCES raw.samples
);
GRANT USAGE ON SCHEMA raw, truth TO tddps_dataset;
GRANT SELECT, INSERT ON raw.datasets, raw.samples, truth.samples TO tddps_dataset;
GRANT SELECT ON public.telemetry TO tddps_dataset;
ALTER TABLE raw.datasets ADD COLUMN IF NOT EXISTS ready boolean NOT NULL DEFAULT true;
ALTER TABLE raw.datasets ADD COLUMN IF NOT EXISTS payload_bytes bigint;
GRANT UPDATE (ready, steps, payload_bytes) ON raw.datasets TO tddps_dataset;

CREATE SCHEMA IF NOT EXISTS benchmark;
CREATE TABLE IF NOT EXISTS benchmark.runs (
    id uuid PRIMARY KEY,
    dataset_id uuid REFERENCES raw.datasets,
    phase text NOT NULL,
    status text NOT NULL DEFAULT 'running',
    started timestamptz NOT NULL DEFAULT clock_timestamp(),
    finished timestamptz,
    target_bytes bigint NOT NULL,
    batch_size int NOT NULL,
    workers int NOT NULL,
    error text
);
CREATE TABLE IF NOT EXISTS benchmark.metrics (
    run_id uuid REFERENCES benchmark.runs,
    machine_id int NOT NULL,
    end_seq int NOT NULL,
    recorded timestamptz DEFAULT clock_timestamp(),
    samples int NOT NULL,
    bytes bigint NOT NULL,
    cpu_s double precision NOT NULL,
    peak_kib bigint NOT NULL,
    alarms int NOT NULL,
    diagnoses int NOT NULL,
    PRIMARY KEY (run_id, machine_id, end_seq)
);
CREATE INDEX IF NOT EXISTS benchmark_time ON benchmark.metrics(run_id,recorded);
CREATE TABLE IF NOT EXISTS benchmark.events (
    run_id uuid REFERENCES benchmark.runs,
    machine_id int NOT NULL,
    seq int NOT NULL,
    signals jsonb NOT NULL,
    diagnosis text,
    PRIMARY KEY (run_id, machine_id, seq)
);
GRANT USAGE ON SCHEMA benchmark TO tddps_dataset, tddps_grafana;
GRANT SELECT, INSERT ON ALL TABLES IN SCHEMA benchmark TO tddps_dataset;
GRANT UPDATE ON benchmark.runs TO tddps_dataset;
GRANT SELECT ON benchmark.runs, benchmark.metrics TO tddps_grafana;
COMMIT;
