-- U1 clients: one row per issued API key (domain-entities.md, Client; BR-KEY-1 to BR-KEY-7).
-- Only the SHA-256 of the key is stored. Clients are never deleted; revocation sets revoked_at.
CREATE TABLE clients (
    id          uuid        PRIMARY KEY,
    key_hash    bytea       NOT NULL UNIQUE CHECK (octet_length(key_hash) = 32),
    label       text        NOT NULL CHECK (char_length(label) BETWEEN 1 AND 64),
    created_at  timestamptz NOT NULL DEFAULT now(),
    revoked_at  timestamptz NULL
);
