-- One-time setup with the RDS master user (database-handoff.md, open item B).
-- bootstrap.py creates the two login roles (passwords come from their Secrets Manager
-- secrets) and then runs this file. It is safe to run again.
--
-- coursefit_migrator owns the `coursefit` schema and runs migrations.
-- coursefit_app can use the schema; table rights are granted by the migrations.

-- The master user needs membership in coursefit_migrator to create a schema it owns
-- (PostgreSQL 16 and later). On RDS the master user can grant itself this.
GRANT coursefit_migrator TO CURRENT_USER;

CREATE SCHEMA IF NOT EXISTS coursefit AUTHORIZATION coursefit_migrator;
GRANT USAGE ON SCHEMA coursefit TO coursefit_app;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;

ALTER ROLE coursefit_migrator SET search_path = coursefit;
ALTER ROLE coursefit_app SET search_path = coursefit;

-- Fail-safe defaults: any app session that doesn't set its own limits gets the short
-- request-path values, never unlimited ones (U1-NFR-T4).
ALTER ROLE coursefit_app SET statement_timeout = '2s';
ALTER ROLE coursefit_app SET lock_timeout = '1s';
ALTER ROLE coursefit_app SET idle_in_transaction_session_timeout = '5s';
