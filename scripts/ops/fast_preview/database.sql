-- One-time setup on the existing OLD Test database. Bind the login via
-- the private DB relay, never grant it membership in the formal roles.
BEGIN;
CREATE ROLE oldfast_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOBYPASSRLS;
CREATE SCHEMA oldfast;
REVOKE ALL ON SCHEMA oldfast FROM PUBLIC;
GRANT USAGE ON SCHEMA oldfast, public TO oldfast_app;
ALTER ROLE oldfast_app SET search_path = oldfast, public;

CREATE TABLE oldfast.applied (
    migration text PRIMARY KEY,
    blob text NOT NULL CHECK (blob ~ '^[0-9a-f]{40}$')
);

-- No formal session, authentication challenge, provider write or external
-- dispatch grants. LIKE copies structure only. Use independent sequences.
DO $setup$
DECLARE
    item text;
    seq text;
    src regclass;
BEGIN
    IF has_schema_privilege('oldfast_app', 'public', 'CREATE') THEN
        RAISE EXCEPTION 'public schema must be read-only for the preview login';
    END IF;
    FOREACH item IN ARRAY ARRAY['user_sessions','admin_sessions','user_remember_devices',
        'outbox_messages','idempotency_records','user_email_verifications','sms_verification_challenges',
        'user_email_change_requests','admin_invitations','password_reset_tokens'] LOOP
        src := to_regclass('public.' || item);
        IF src IS NULL THEN
            IF item IN ('user_sessions','admin_sessions','user_remember_devices','outbox_messages') THEN
                RAISE EXCEPTION 'missing required table %', item;
            END IF;
            CONTINUE;
        END IF;
        EXECUTE format('CREATE TABLE oldfast.%I (LIKE %s INCLUDING ALL)', item, src);
        IF EXISTS (SELECT FROM information_schema.columns WHERE table_schema='oldfast'
                   AND table_name=item AND column_name='id' AND column_default LIKE 'nextval(%') THEN
            seq := item || '_id_seq';
            EXECUTE format('CREATE SEQUENCE oldfast.%I OWNED BY oldfast.%I.id', seq, item);
            EXECUTE format('ALTER TABLE oldfast.%I ALTER COLUMN id SET DEFAULT nextval(%L)', item, 'oldfast.' || seq);
        END IF;
        EXECUTE format('GRANT SELECT,INSERT,UPDATE,DELETE ON oldfast.%I TO oldfast_app', item);
    END LOOP;
    GRANT USAGE ON ALL SEQUENCES IN SCHEMA oldfast TO oldfast_app;

    -- Explicit shared business data. No automatic grants on future tables.
    FOR item IN SELECT tablename FROM pg_tables WHERE schemaname='public' AND
        tablename NOT IN ('content_banner_import_jobs','content_banner_import_rows','content_banner_asset_operations') AND
        tablename ~ '^(users$|admins$|admin_(roles|permissions|totp_methods|webauthn_credentials|recovery_codes)$|audit_logs$|catalog_|gacha_|draw_|wallets$|point_(lots|operations|ledger_entries|balance_snapshots|lot_reservations|adjustments)$|user_(prizes|prize_status_histories|tags|tag_assignments)$|prize_inventor|banners?$|content_|shipping_addresses$)' LOOP
        EXECUTE format('GRANT SELECT,INSERT,UPDATE ON public.%I TO oldfast_app', item);
        IF EXISTS (SELECT FROM information_schema.columns WHERE table_schema='public'
                   AND table_name=item AND column_name='id') THEN
            seq := pg_get_serial_sequence('public.' || item, 'id');
            IF seq IS NOT NULL THEN
                EXECUTE format('GRANT USAGE ON SEQUENCE %s TO oldfast_app', seq);
            END IF;
        END IF;
    END LOOP;
    FOR item IN SELECT tablename FROM pg_tables WHERE schemaname='public' AND
        tablename ~ '^(content_banner_import_jobs$|content_banner_import_rows$|content_banner_asset_operations$|payments$|payment_status_histories$|payment_receipt_snapshots$|point_purchase_plans$|member_rank_|qa_|pre_registration_settings$|referral_point_settings$|point_purchase_plan_limited_bonus_campaigns$|user_phone_numbers$|user_referrals$|admin_authentication_policy$|shipping_|login_gacha|site_|notices$|news$|settings$)' LOOP
        EXECUTE format('GRANT SELECT ON public.%I TO oldfast_app', item);
    END LOOP;
    IF has_table_privilege('oldfast_app','public.outbox_messages','INSERT')
        OR has_table_privilege('oldfast_app','public.user_sessions','SELECT')
        OR has_table_privilege('oldfast_app','public.admin_sessions','SELECT') THEN
        RAISE EXCEPTION 'inherited formal grants';
    END IF;
END
$setup$;
COMMIT;
