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
COMMIT;
