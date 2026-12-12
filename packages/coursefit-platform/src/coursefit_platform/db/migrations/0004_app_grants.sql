-- The app role may only read and write rows in U1's tables (U1-NFR-S4, U1-NFR-M4).
-- It gets no rights on schema_migrations and can't create, alter, or drop anything.
GRANT SELECT, INSERT, UPDATE, DELETE
    ON clients, plans, rate_limit_counters, auth_failure_counters
    TO coursefit_app;
