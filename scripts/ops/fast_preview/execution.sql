-- Once per OLD Test enrollment, after database.sql. No public schema changes.
BEGIN;
CREATE TABLE oldfast.execution (
    ordinal bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    migration text UNIQUE NOT NULL REFERENCES oldfast.applied(migration),
    source text NOT NULL CHECK (source ~ '^[0-9a-f]{40}$'),
    sql_digest text NOT NULL CHECK (sql_digest ~ '^[0-9a-f]{64}$'),
    review_digest text NOT NULL CHECK (review_digest ~ '^[0-9a-f]{64}$'),
    tier char(1) NOT NULL CHECK (tier IN ('A','B')),
    affected bigint NOT NULL CHECK (affected >= 0),
    committed_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
GRANT USAGE ON SCHEMA oldfast TO oldfast_ddl;
GRANT SELECT, INSERT ON oldfast.applied, oldfast.execution TO oldfast_ddl;
GRANT USAGE ON SEQUENCE oldfast.execution_ordinal_seq TO oldfast_ddl;
REVOKE INSERT, UPDATE ON public.content_banner_import_jobs, public.content_banner_import_rows,
    public.content_banner_asset_operations FROM oldfast_app;
COMMIT;
