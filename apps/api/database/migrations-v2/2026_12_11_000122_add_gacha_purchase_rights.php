<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Support\Facades\DB;

return new class extends Migration
{
    public function up(): void
    {
        DB::unprepared(<<<'SQL'
            ALTER TABLE catalog_gacha_versions
                ADD COLUMN purchase_right_unit_amount bigint,
                ADD COLUMN purchase_right_max_count integer,
                ADD CONSTRAINT catalog_gacha_versions_purchase_right_check CHECK (
                    (purchase_right_unit_amount IS NULL AND purchase_right_max_count IS NULL)
                    OR (purchase_right_unit_amount IS NOT NULL
                        AND purchase_right_unit_amount BETWEEN 1 AND 9007199254740991
                        AND (purchase_right_max_count IS NULL OR purchase_right_max_count BETWEEN 1 AND 1000000)
                        AND purchase_amount_mode = 'none' AND allowed_draw_counts @> '[1]'::jsonb
                        AND NOT (purchase_count_mode = 'eq' AND purchase_count_value = 0)
                        AND NOT (purchase_count_mode = 'lt' AND purchase_count_value = 1))
                );
            ALTER TABLE catalog_gachas ADD COLUMN purchase_right_closed_at timestamptz;
            CREATE OR REPLACE FUNCTION v2_catalog_guard_purchase_right_close() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                IF OLD.purchase_right_closed_at IS NOT NULL
                    AND NEW.purchase_right_closed_at IS DISTINCT FROM OLD.purchase_right_closed_at THEN
                    RAISE EXCEPTION 'Purchase right closure is immutable';
                END IF;
                IF NEW.current_publish_end_at IS DISTINCT FROM OLD.current_publish_end_at
                    AND (OLD.purchase_right_closed_at IS NOT NULL OR OLD.current_publish_end_at <= statement_timestamp())
                    AND OLD.first_published_at IS NOT NULL AND EXISTS (
                        SELECT 1 FROM catalog_gacha_versions
                        WHERE gacha_id = OLD.id AND published_at IS NOT NULL AND purchase_right_unit_amount IS NOT NULL
                    ) THEN
                    RAISE EXCEPTION 'The ended purchase right period is immutable';
                END IF;
                RETURN NEW;
            END;
            $$;
            -- Compare the two values in the function so the lifecycle migration can recreate its deadline column.
            CREATE TRIGGER catalog_gachas_purchase_right_close_guard BEFORE UPDATE
                ON catalog_gachas FOR EACH ROW EXECUTE FUNCTION v2_catalog_guard_purchase_right_close();
            ALTER TABLE draw_requests
                ADD COLUMN purchase_right_amount_snapshot numeric(38,0),
                ADD COLUMN purchase_right_earned_snapshot numeric(38,0),
                ADD COLUMN purchase_right_used_snapshot numeric(38,0),
                ADD CONSTRAINT draw_requests_purchase_right_check CHECK (
                    num_nonnulls(purchase_right_amount_snapshot, purchase_right_earned_snapshot, purchase_right_used_snapshot) = 0
                    OR (num_nonnulls(purchase_right_amount_snapshot, purchase_right_earned_snapshot, purchase_right_used_snapshot) = 3
                        AND NOT is_qa_draw AND purchase_right_amount_snapshot >= 0
                        AND purchase_right_earned_snapshot >= 0 AND purchase_right_used_snapshot >= 0)
                );
            ALTER TABLE export_jobs
                ADD COLUMN gacha_public_id uuid REFERENCES catalog_gachas(public_id) ON DELETE RESTRICT,
                ADD COLUMN remaining_only boolean,
                DROP CONSTRAINT export_jobs_values_check;
            ALTER TABLE export_jobs
            ADD CONSTRAINT export_jobs_values_check CHECK (
                report_type::text = ANY (ARRAY[
                    'sales'::text,
                    'adjustments'::text,
                    'point_ledger'::text,
                    'draw_results'::text,
                    'point_snapshots'::text,
                    'gacha_purchase_rights'::text
                ])
                AND status::text = ANY (ARRAY[
                    'queued'::text,
                    'processing'::text,
                    'completed'::text,
                    'failed'::text,
                    'expired'::text
                ])
                AND period_type::text = ANY (ARRAY['month'::text, 'date'::text, 'gacha'::text])
                AND ((report_type = 'gacha_purchase_rights' AND period_type = 'gacha' AND gacha_public_id IS NOT NULL AND remaining_only IS NOT NULL AND qa_filter = 'normal')
                    OR (report_type <> 'gacha_purchase_rights' AND period_type <> 'gacha' AND gacha_public_id IS NULL AND remaining_only IS NULL))
                AND qa_filter::text = ANY (ARRAY['normal'::text, 'qa'::text, 'all'::text])
                AND canonical_filter_hash ~ '^[0-9a-f]{64}$'
                AND query_version ~ '^[a-z0-9][a-z0-9._-]{0,31}$'
                AND attempts <= 3
                AND expires_at > data_cutoff_at
                AND (
                    (period_type = 'month' AND period_month ~ '^[0-9]{4}-(0[1-9]|1[0-2])$' AND period_date IS NULL)
                    OR
                    (period_type = 'date' AND period_month IS NULL AND period_date IS NOT NULL)
                    OR (period_type = 'gacha' AND period_month IS NULL AND period_date IS NULL)
                )
                AND (
                    (status = 'queued' AND locked_at IS NULL AND locked_by IS NULL AND lease_expires_at IS NULL
                        AND completed_at IS NULL AND failed_at IS NULL)
                    OR
                    (status = 'processing' AND locked_at IS NOT NULL AND locked_by IS NOT NULL
                        AND lease_expires_at IS NOT NULL AND started_at IS NOT NULL
                        AND completed_at IS NULL AND failed_at IS NULL)
                    OR
                    (status = 'completed' AND locked_at IS NULL AND locked_by IS NULL
                        AND lease_expires_at IS NULL AND completed_at IS NOT NULL
                        AND failed_at IS NULL AND row_count IS NOT NULL AND byte_size IS NOT NULL
                        AND sha256 ~ '^[0-9a-f]{64}$'
                        AND private_object_key LIKE 'v2/private/exports/%')
                    OR
                    (status = 'failed' AND locked_at IS NULL AND locked_by IS NULL
                        AND lease_expires_at IS NULL AND failed_at IS NOT NULL
                        AND failure_code ~ '^[a-z][a-z0-9_.:-]{0,63}$')
                    OR
                    (status = 'expired' AND locked_at IS NULL AND locked_by IS NULL
                        AND lease_expires_at IS NULL AND completed_at IS NOT NULL)
                )
            );
            CREATE INDEX payments_user_status_success_time_idx ON payments (user_id, status, succeeded_at);
            CREATE OR REPLACE FUNCTION v2_catalog_guard_purchase_condition() RETURNS trigger LANGUAGE plpgsql AS $$
            DECLARE gacha catalog_gachas%ROWTYPE;
            DECLARE published catalog_gacha_versions%ROWTYPE;
            BEGIN
                SELECT * INTO STRICT gacha FROM catalog_gachas WHERE id = NEW.gacha_id;
                IF NEW.purchase_right_unit_amount IS NOT NULL AND gacha.gacha_type <> 'standard' THEN
                    RAISE EXCEPTION 'Purchase rights require a standard Gacha';
                END IF;
                IF gacha.gacha_type = 'signup_once' AND (NEW.purchase_count_mode <> 'none' OR NEW.purchase_amount_mode <> 'none') THEN
                    RAISE EXCEPTION 'Signup Gacha cannot have purchase conditions';
                END IF;
                IF gacha.first_published_at IS NOT NULL THEN
                    SELECT * INTO published FROM catalog_gacha_versions
                        WHERE gacha_id = gacha.id AND published_at IS NOT NULL ORDER BY version_number LIMIT 1;
                    IF published.id IS NULL OR ROW(NEW.purchase_count_mode, NEW.purchase_count_value, NEW.purchase_amount_mode, NEW.purchase_amount_value, NEW.purchase_right_unit_amount, NEW.purchase_right_max_count)
                        IS DISTINCT FROM ROW(published.purchase_count_mode, published.purchase_count_value, published.purchase_amount_mode, published.purchase_amount_value, published.purchase_right_unit_amount, published.purchase_right_max_count) THEN
                        RAISE EXCEPTION 'Published Gacha purchase conditions are immutable';
                    END IF;
                END IF;
                RETURN NEW;
            END;
            $$;
            CREATE OR REPLACE FUNCTION v2_draw_guard_purchase_snapshot() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                IF TG_OP = 'TRUNCATE' THEN
                    RAISE EXCEPTION 'Draw purchase snapshots are immutable';
                END IF;
                IF TG_OP = 'DELETE' THEN
                    IF (OLD.purchase_count_snapshot IS NOT NULL OR OLD.purchase_right_amount_snapshot IS NOT NULL) THEN
                        RAISE EXCEPTION 'Draw purchase snapshots are immutable';
                    END IF;
                    RETURN OLD;
                END IF;
                IF ROW(NEW.purchase_count_snapshot, NEW.purchase_amount_snapshot, NEW.purchase_right_amount_snapshot, NEW.purchase_right_earned_snapshot, NEW.purchase_right_used_snapshot)
                    IS DISTINCT FROM ROW(OLD.purchase_count_snapshot, OLD.purchase_amount_snapshot, OLD.purchase_right_amount_snapshot, OLD.purchase_right_earned_snapshot, OLD.purchase_right_used_snapshot)
                    OR ((OLD.purchase_count_snapshot IS NOT NULL OR OLD.purchase_right_amount_snapshot IS NOT NULL) AND (
                        NEW.user_id IS DISTINCT FROM OLD.user_id OR NEW.created_at IS DISTINCT FROM OLD.created_at
                        OR NEW.gacha_version_id IS DISTINCT FROM OLD.gacha_version_id
                        OR NEW.is_qa_draw IS DISTINCT FROM OLD.is_qa_draw)) THEN
                    RAISE EXCEPTION 'Draw purchase snapshots are immutable';
                END IF;
                RETURN NEW;
            END;
            $$;
            SQL);
    }

    public function down(): void
    {
        throw new LogicException('Purchase rights require a forward-only correction.');
    }
};
