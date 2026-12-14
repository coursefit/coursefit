-- U2 C5 roster snapshot (aidlc-docs/construction/u2-cornell/c5-roster/functional-design/domain-entities.md).
-- Owned by C5 (Aryan); kept in U1's folder for one ordered migration history (C5 FD Q5), reviewed by U1.
-- Readers only see the snapshot roster_active points at; a swap is one short UPDATE (BR-C5-SW-2).

CREATE TABLE roster_snapshot (
    id                        bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    term                      text        NOT NULL,
    created_at                timestamptz NOT NULL DEFAULT now(),
    field_map_version         text        NOT NULL,
    course_count              integer     NOT NULL CHECK (course_count >= 0),
    subject_count             integer     NOT NULL CHECK (subject_count >= 0),
    carried_forward_subjects  text[]      NOT NULL DEFAULT '{}',
    skipped_classes           integer     NOT NULL DEFAULT 0 CHECK (skipped_classes >= 0)
);

-- One row per roster listing. `data` is the U0 Course JSON; reads validate it through U0.
CREATE TABLE roster_course (
    snapshot_id     bigint NOT NULL REFERENCES roster_snapshot (id) ON DELETE CASCADE,
    course_id       text   NOT NULL,
    subject         text   NOT NULL,
    catalog_number  text   NOT NULL,
    listing_keys    text[] NOT NULL,
    data            jsonb  NOT NULL,
    PRIMARY KEY (snapshot_id, course_id)
);

CREATE INDEX roster_course_subject_idx ON roster_course (snapshot_id, subject);
CREATE INDEX roster_course_listing_keys_idx ON roster_course USING gin (listing_keys);

-- The live-snapshot pointer, one row per term.
CREATE TABLE roster_active (
    term         text        PRIMARY KEY,
    snapshot_id  bigint      NOT NULL REFERENCES roster_snapshot (id),
    swapped_at   timestamptz NOT NULL DEFAULT now()
);

-- Same rights as U1's tables (0004_app_grants.sql): rows only, no DDL.
GRANT SELECT, INSERT, UPDATE, DELETE
    ON roster_snapshot, roster_course, roster_active
    TO coursefit_app;
