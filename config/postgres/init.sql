\getenv archive_password TDDPS_ARCHIVE_PASSWORD
\getenv grafana_password TDDPS_GRAFANA_DB_PASSWORD

BEGIN;

CREATE ROLE tddps_archive LOGIN PASSWORD :'archive_password';
CREATE ROLE tddps_grafana LOGIN PASSWORD :'grafana_password';
REVOKE CREATE ON SCHEMA public FROM PUBLIC;

CREATE TABLE telemetry (
    run_id uuid NOT NULL,
    machine_id integer NOT NULL,
    field text NOT NULL,
    model_time_ms bigint NOT NULL,
    received_at timestamptz NOT NULL,
    point jsonb NOT NULL,
    PRIMARY KEY (run_id, machine_id, field, model_time_ms)
);

CREATE TABLE equipment_incidents (
    run_id uuid NOT NULL,
    machine_id integer NOT NULL,
    machine_name text NOT NULL,
    started_model_ms bigint NOT NULL,
    fault_id text NOT NULL,
    title text NOT NULL,
    first_seen_at timestamptz NOT NULL,
    last_model_ms bigint NOT NULL,
    phase_label text NOT NULL,
    diagnosis_model_ms bigint,
    diagnosis_title text,
    PRIMARY KEY (run_id, machine_id, started_model_ms)
);

CREATE INDEX equipment_incidents_first_seen_idx ON equipment_incidents (first_seen_at);

GRANT INSERT ON telemetry TO tddps_archive;
GRANT SELECT, INSERT, UPDATE ON equipment_incidents TO tddps_archive;
GRANT SELECT ON equipment_incidents TO tddps_grafana;

COMMIT;
