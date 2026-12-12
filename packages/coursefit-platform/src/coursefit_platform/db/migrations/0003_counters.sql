-- U1 rate-limit counters (BR-RL-1 to BR-RL-6) and failed-login counters (BR-AF-1 to BR-AF-5).
-- Rows from ended windows are deleted as new ones are written. The ip_hash is a plain SHA-256,
-- which can be reversed for IPv4; short retention is the privacy control (BR-AF-4).
CREATE TABLE rate_limit_counters (
    client_id     uuid        NOT NULL REFERENCES clients (id) ON DELETE RESTRICT,
    bucket        text        NOT NULL CHECK (bucket IN ('all_minute', 'model_minute', 'model_day')),
    window_start  timestamptz NOT NULL,
    count         integer     NOT NULL CHECK (count >= 0),
    PRIMARY KEY (client_id, bucket, window_start)
);

CREATE TABLE auth_failure_counters (
    ip_hash       bytea       NOT NULL CHECK (octet_length(ip_hash) = 32),
    window_start  timestamptz NOT NULL,
    count         integer     NOT NULL CHECK (count >= 0),
    PRIMARY KEY (ip_hash, window_start)
);
