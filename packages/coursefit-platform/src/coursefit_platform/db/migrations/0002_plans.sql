-- U1 plans: one row per plan (domain-entities.md, StoredPlan; BR-PL-1 to BR-PL-11).
-- `state` holds the U0 Plan fields that aren't columns, as JSON text written by the U0 models.
CREATE TABLE plans (
    id               uuid        PRIMARY KEY,
    client_id        uuid        NOT NULL REFERENCES clients (id) ON DELETE RESTRICT,
    version          integer     NOT NULL CHECK (version >= 1),
    term             text        NOT NULL,
    requirement_id   text        NULL,
    selection_count  integer     NOT NULL CHECK (selection_count >= 0),
    state            jsonb       NOT NULL,
    created_at       timestamptz NOT NULL,
    last_activity    timestamptz NOT NULL
);

CREATE INDEX plans_client_activity_idx ON plans (client_id, last_activity DESC);
CREATE INDEX plans_last_activity_idx ON plans (last_activity);
