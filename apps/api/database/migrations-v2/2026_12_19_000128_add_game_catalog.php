<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Support\Facades\DB;

return new class extends Migration
{
    public function up(): void
    {
        DB::unprepared(<<<'SQL'
            ALTER TABLE game_parents ADD COLUMN how_to_play text, ADD COLUMN important_notes text,
                ADD COLUMN sort_order integer NOT NULL DEFAULT 0 CHECK(sort_order>=0),
                ADD CHECK (length(how_to_play)<=10000 AND length(important_notes)<=10000);
            CREATE INDEX game_listing ON game_parents(sort_order,id) WHERE current_id IS NOT NULL AND NOT ended;
            CREATE INDEX game_history ON game_rounds(user_id,occurred_at DESC,id DESC);
            CREATE INDEX game_parent_days ON game_rounds(parent_id,business_day,bet);

            ALTER TABLE game_candidates ADD COLUMN show_lineup boolean NOT NULL DEFAULT true,
                ADD COLUMN conditions jsonb NOT NULL DEFAULT '{}' CHECK(jsonb_typeof(conditions)='object');
            ALTER TABLE game_details ADD COLUMN show_lineup boolean NOT NULL DEFAULT true;
            ALTER TABLE catalog_gacha_version_prizes ADD COLUMN game_reference integer
                CHECK(game_reference IS NULL OR (game_rank IS NOT NULL AND game_reference>=0));

            -- A null plan distinguishes legacy publications and build-only switches.
            ALTER TABLE game_releases ADD COLUMN reference_plan jsonb, ADD COLUMN reference_actor uuid REFERENCES admins(public_id),
                ADD CHECK ((reference_plan IS NULL)=(reference_actor IS NULL) AND jsonb_typeof(reference_plan)='array');
            CREATE TABLE game_references (
                parent_id uuid NOT NULL REFERENCES game_parents, external_id varchar(64) NOT NULL,
                status text NOT NULL CHECK(status IN ('never','active','cleared')), remaining bigint,
                CHECK ((status='active')=(remaining IS NOT NULL)), PRIMARY KEY(parent_id,external_id)
            );
            CREATE INDEX game_stock_warning ON game_references(parent_id,external_id) WHERE remaining<=0;
            CREATE TABLE game_reference_applications (
                release_id uuid PRIMARY KEY REFERENCES game_releases, applied_at timestamptz NOT NULL DEFAULT clock_timestamp()
            );
            CREATE TRIGGER immutable BEFORE UPDATE OR DELETE ON game_reference_applications
                FOR EACH ROW EXECUTE FUNCTION game_immutable();

            -- Only remove the four game condition defaults. Other kinds, rights, economics
            -- and pinned revisions keep the same validation as the preceding migration.
            CREATE OR REPLACE FUNCTION v2_catalog_guard_typed_version()
             RETURNS trigger
             LANGUAGE plpgsql
            AS $function$
            DECLARE kind text;
            DECLARE first_publication timestamptz;
            BEGIN
                SELECT gacha_type, first_published_at INTO STRICT kind, first_publication FROM catalog_gachas WHERE id = NEW.gacha_id;
                IF kind = 'standard' THEN
                    IF NEW.total_count IS NULL OR NEW.total_count <= 0 OR NEW.price_points <= 0
                       OR NEW.minimum_exchange_points IS NOT NULL THEN
                        RAISE EXCEPTION 'Standard Gacha requires positive price and total count';
                    END IF;
                ELSIF kind = 'game' THEN
                    IF NEW.price_points NOT BETWEEN 1 AND 2147483647 OR NEW.total_count IS NOT NULL
                        OR NEW.allowed_draw_counts IS DISTINCT FROM '[1]'::jsonb OR NEW.daily_draw_limit <> 0
                        OR NEW.minimum_exchange_points IS NOT NULL
                        OR NEW.purchase_right_unit_amount IS NOT NULL
                        OR NEW.purchase_right_max_count IS NOT NULL THEN
                        RAISE EXCEPTION 'Invalid game economics';
                    END IF;
                    IF NEW.status='published' THEN
                        PERFORM game_validate_probability(NEW.id,NEW.published_probability_version_id);
                        IF NOT EXISTS (
                            SELECT FROM game_sets s WHERE s.version_id=NEW.id AND s.probability_id=NEW.published_probability_version_id
                            AND NOT EXISTS (SELECT FROM catalog_gacha_version_prizes p WHERE p.gacha_version_id=NEW.id AND
                                (s.rank_revisions->>(p.game_rank-1))::bigint IS DISTINCT FROM p.published_rank_revision_id)
                        ) THEN RAISE EXCEPTION 'Missing game snapshot'; END IF;
                    END IF;
                ELSIF kind IN ('login_daily', 'signup_once') THEN
                    IF first_publication IS NOT NULL THEN
                        RAISE EXCEPTION 'Published login Gacha versions are immutable';
                    END IF;
                    IF NEW.total_count IS NOT NULL OR NEW.category_id IS NOT NULL OR NEW.price_points < 0
                       OR NEW.allowed_draw_counts IS DISTINCT FROM '[1]'::jsonb
                       OR (kind = 'signup_once' AND (NEW.audience_code <> 'all_users' OR NEW.first_time_eligible_days <> 7))
                       OR (kind = 'login_daily' AND (NEW.daily_draw_limit <> 1 OR NEW.minimum_exchange_points IS NULL
                           OR NEW.first_time_eligible_days NOT BETWEEN 1 AND 365))
                       OR (kind = 'signup_once' AND (NEW.price_points <> 0 OR NEW.daily_draw_limit <> 0 OR NEW.minimum_exchange_points IS NOT NULL)) THEN
                        RAISE EXCEPTION 'Login Gacha economics do not match its Canonical type';
                    END IF;
                    IF NEW.status = 'published' AND EXISTS (
                        SELECT 1 FROM catalog_gacha_version_prizes relation
                        WHERE relation.gacha_version_id = NEW.id
                          AND (relation.published_rank_revision_id IS NULL OR relation.published_video_revision_id IS NULL)
                    ) THEN
                        RAISE EXCEPTION 'Published login Gacha requires pinned presentation revisions';
                    END IF;
                ELSE
                    RAISE EXCEPTION 'Unknown Canonical Gacha type';
                END IF;
                RETURN NEW;
            END;
            $function$;

            CREATE TABLE game_daily_returns (
                parent_id uuid NOT NULL REFERENCES game_parents, business_day date NOT NULL,
                bet integer NOT NULL CHECK(bet>0), rounds bigint NOT NULL CHECK(rounds>=0),
                points numeric(38,0) NOT NULL CHECK(points>=0),
                PRIMARY KEY(parent_id,business_day,bet)
            );
            CREATE OR REPLACE FUNCTION game_rebuild_returns(target uuid) RETURNS void LANGUAGE plpgsql AS $$
            BEGIN
                -- Separate statements under READ COMMITTED obtain a fresh snapshot after the parent wait.
                PERFORM 1 FROM game_parents WHERE id=target FOR UPDATE;
                IF EXISTS (SELECT FROM game_rounds g JOIN draw_requests q ON q.id=g.draw_request_id
                    WHERE g.parent_id=target AND q.is_qa_draw) THEN
                    RAISE EXCEPTION 'Unexpected QA game draw';
                END IF;
                DELETE FROM game_daily_returns WHERE parent_id=target;
                INSERT INTO game_daily_returns(parent_id,business_day,bet,rounds,points)
                    SELECT parent_id,business_day,bet,count(*),sum(score)
                    FROM game_rounds g WHERE parent_id=target
                        AND NOT EXISTS (SELECT FROM game_fixed_wins WHERE round_id=g.id)
                    GROUP BY parent_id,business_day,bet;
            END $$;

            -- Both insert paths are transactional, including during a rolling upgrade.
            -- The fixed mark follows the award. Reverse only its contribution, never stock.
            CREATE OR REPLACE FUNCTION game_record_win() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                IF EXISTS (SELECT FROM draw_requests WHERE id=NEW.draw_request_id AND is_qa_draw) THEN
                    RAISE EXCEPTION 'Unexpected QA game draw';
                END IF;
                UPDATE game_references s SET remaining=s.remaining-1
                    FROM draw_results r JOIN catalog_gacha_version_prizes v ON v.id=r.gacha_version_prize_id
                    JOIN catalog_prizes p ON p.id=v.prize_id
                    WHERE r.id=NEW.draw_result_id AND s.parent_id=NEW.parent_id
                        AND s.external_id=p.external_id AND s.status='active';
                INSERT INTO game_daily_returns AS t(parent_id,business_day,bet,rounds,points)
                    VALUES (NEW.parent_id,NEW.business_day,NEW.bet,1,NEW.score)
                    ON CONFLICT(parent_id,business_day,bet) DO UPDATE SET rounds=t.rounds+1,points=t.points+excluded.points;
                RETURN NEW;
            END $$;
            CREATE OR REPLACE FUNCTION game_exclude_fixed() RETURNS trigger LANGUAGE plpgsql AS $$
            DECLARE g game_rounds%ROWTYPE;
            BEGIN
                SELECT * INTO STRICT g FROM game_rounds WHERE id=NEW.round_id;
                UPDATE game_daily_returns SET rounds=rounds-1,points=points-g.score
                    WHERE parent_id=g.parent_id AND business_day=g.business_day AND bet=g.bet;
                IF NOT FOUND THEN RAISE EXCEPTION 'Missing game return contribution'; END IF;
                DELETE FROM game_daily_returns WHERE parent_id=g.parent_id AND business_day=g.business_day
                    AND bet=g.bet AND rounds=0;
                RETURN NEW;
            END $$;
            CREATE TRIGGER game_record_win AFTER INSERT ON game_rounds FOR EACH ROW EXECUTE FUNCTION game_record_win();
            CREATE TRIGGER game_exclude_fixed AFTER INSERT ON game_fixed_wins FOR EACH ROW EXECUTE FUNCTION game_exclude_fixed();
            DO $$
            DECLARE target uuid;
            BEGIN
                FOR target IN SELECT id FROM game_parents ORDER BY id LOOP
                    PERFORM game_rebuild_returns(target);
                END LOOP;
            END $$;
            SQL);
    }

    public function down(): void
    {
        throw new LogicException('Retain game catalog records and use a forward correction.');
    }
};
