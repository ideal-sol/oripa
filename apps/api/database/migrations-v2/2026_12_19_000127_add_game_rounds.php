<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Support\Facades\DB;

return new class extends Migration
{
    public function up(): void
    {
        DB::unprepared(<<<'SQL'
            ALTER TABLE game_builds ADD COLUMN stopped_at timestamptz,
                ADD COLUMN removal text CHECK(removal IN ('pending','deleted'));
            UPDATE game_builds SET stopped_at=clock_timestamp() WHERE NOT enabled;
            ALTER TABLE game_builds ADD CHECK (enabled=(stopped_at IS NULL) AND (removal IS NULL OR NOT enabled));
            ALTER TABLE game_parents ADD COLUMN recovery_id uuid REFERENCES game_builds,
                ADD COLUMN state_version bigint NOT NULL DEFAULT 1 CHECK(state_version>0),
                ADD COLUMN public_state text CHECK(public_state IN ('selling','paused','ended'));

            -- Only switches that actually took effect count. Scheduled releases have a
            -- durable job even if cancelled. Direct publication always sets current_id.
            CREATE TABLE game_exposures (
                parent_id uuid NOT NULL REFERENCES game_parents, build_id uuid NOT NULL REFERENCES game_builds,
                last_use timestamptz NOT NULL, PRIMARY KEY(parent_id,build_id)
            );
            INSERT INTO game_exposures
                WITH activated AS (
                    SELECT r.parent_id,r.build_id,
                        lead(e.created_at,1,statement_timestamp()) OVER (PARTITION BY r.parent_id ORDER BY e.id) AS last_use
                    FROM game_events e JOIN game_releases r
                        ON r.parent_id=e.parent_id AND r.id::text=split_part(e.detail,' ',1)
                    LEFT JOIN game_schedules j ON j.release_id=r.id
                    WHERE (j.id IS NULL AND e.action IN ('publish','switch'))
                        OR (j.status='completed' AND e.action='completed')
                )
                SELECT parent_id,build_id,max(last_use) FROM activated GROUP BY parent_id,build_id;
            CREATE OR REPLACE FUNCTION game_state(p game_parents, at_time timestamptz) RETURNS text LANGUAGE sql STABLE AS $$
                SELECT CASE WHEN p.current_id IS NULL THEN NULL
                    WHEN p.ended OR at_time<p.publish_start_at OR at_time>=p.publish_end_at THEN 'ended'
                    WHEN p.paused OR NOT EXISTS (SELECT FROM game_details WHERE release_id=p.current_id AND available)
                        THEN 'paused' ELSE 'selling' END
            $$;
            UPDATE game_parents p SET public_state=game_state(p,statement_timestamp());
            CREATE OR REPLACE FUNCTION game_advance() RETURNS trigger LANGUAGE plpgsql AS $$
            DECLARE t timestamptz := clock_timestamp();
            BEGIN
                NEW.public_state := game_state(NEW,t);
                NEW.state_version := OLD.state_version +
                    (NEW.public_state IS DISTINCT FROM OLD.public_state OR NEW.current_id IS DISTINCT FROM OLD.current_id)::int;
                IF OLD.current_id IS DISTINCT FROM NEW.current_id OR OLD.recovery_id IS DISTINCT FROM NEW.recovery_id THEN
                    INSERT INTO game_exposures(parent_id,build_id,last_use)
                        SELECT NEW.id,build,t FROM (
                            SELECT build_id AS build FROM game_releases WHERE id IN (OLD.current_id,NEW.current_id)
                            UNION SELECT OLD.recovery_id WHERE OLD.public_state='ended' AND OLD.recovery_id IS NOT NULL
                        ) used ON CONFLICT(parent_id,build_id) DO UPDATE SET last_use=excluded.last_use;
                END IF;
                RETURN NEW;
            END $$;
            CREATE TRIGGER game_advance BEFORE UPDATE ON game_parents FOR EACH ROW EXECUTE FUNCTION game_advance();

            CREATE TABLE game_confirmations (
                id bigserial PRIMARY KEY, parent_id uuid NOT NULL REFERENCES game_parents,
                sale_id uuid NOT NULL REFERENCES game_builds, recovery_id uuid REFERENCES game_builds,
                source_ids jsonb NOT NULL, formats jsonb NOT NULL, measures jsonb NOT NULL,
                actor uuid NOT NULL REFERENCES admins(public_id), confirmed_at timestamptz NOT NULL DEFAULT clock_timestamp()
            );
            CREATE INDEX game_confirmed ON game_confirmations(parent_id,sale_id,recovery_id);
            CREATE TRIGGER immutable BEFORE UPDATE OR DELETE ON game_confirmations FOR EACH ROW EXECUTE FUNCTION game_immutable();

            CREATE TABLE game_balances (
                user_id bigint PRIMARY KEY REFERENCES users, seq bigint NOT NULL CHECK(seq>0)
            );
            CREATE TABLE game_spin_keys (
                id bigserial PRIMARY KEY, user_id bigint NOT NULL REFERENCES users, parent_id uuid NOT NULL REFERENCES game_parents,
                spin_id varchar(64) NOT NULL CHECK(spin_id ~ '^[A-Za-z0-9-]{8,64}$'), request_hash char(64),
                first_received_at timestamptz NOT NULL, state text NOT NULL, finalized_at timestamptz,
                recovery_expires_at timestamptz NOT NULL, rejection text, round_id uuid UNIQUE,
                UNIQUE(user_id,parent_id,spin_id), UNIQUE(id,user_id,parent_id,round_id),
                CHECK((state='accepted')=(finalized_at IS NULL) AND (state='won')=(round_id IS NOT NULL)
                    AND (state='invalid' OR request_hash IS NOT NULL) AND
                    ((state IN ('accepted','won') AND rejection IS NULL)
                     OR (state IN ('invalid','refused') AND rejection IS NOT NULL AND
                        ((state='invalid' AND rejection='ROUND_NOT_FOUND') OR (state='refused' AND
                         rejection IN ('BET_UNAVAILABLE','NOT_ELIGIBLE','SMS_REQUIRED','INSUFFICIENT_BALANCE'))))))
            );
            CREATE TRIGGER immutable BEFORE UPDATE OF id,user_id,parent_id,spin_id,request_hash,first_received_at
                OR DELETE ON game_spin_keys FOR EACH ROW EXECUTE FUNCTION game_immutable();
            CREATE TRIGGER final BEFORE UPDATE OF state,finalized_at,rejection,round_id ON game_spin_keys
                FOR EACH ROW WHEN (OLD.state <> 'accepted') EXECUTE FUNCTION game_immutable();
            CREATE INDEX game_due_recovery ON game_spin_keys(recovery_expires_at) WHERE state='won';
            CREATE TABLE game_rounds (
                id uuid PRIMARY KEY, key_id bigint NOT NULL UNIQUE, user_id bigint NOT NULL,
                parent_id uuid NOT NULL, detail_id uuid NOT NULL REFERENCES game_details,
                draw_request_id bigint NOT NULL UNIQUE REFERENCES draw_requests,
                draw_result_id bigint NOT NULL UNIQUE REFERENCES draw_results,
                user_prize_id bigint NOT NULL UNIQUE REFERENCES user_prizes, bet integer NOT NULL CHECK(bet>0),
                score bigint NOT NULL CHECK(score>=0), rank_index smallint NOT NULL CHECK(rank_index BETWEEN 0 AND 5),
                grade_label text, occurred_at timestamptz NOT NULL,
                business_day date GENERATED ALWAYS AS ((occurred_at AT TIME ZONE 'Asia/Tokyo')::date) STORED,
                FOREIGN KEY(key_id,user_id,parent_id,id) REFERENCES game_spin_keys(id,user_id,parent_id,round_id)
            );
            ALTER TABLE game_spin_keys ADD FOREIGN KEY(round_id) REFERENCES game_rounds DEFERRABLE INITIALLY DEFERRED;
            CREATE INDEX game_daily ON game_rounds(user_id,parent_id,business_day);
            CREATE INDEX game_by_detail ON game_rounds(detail_id);
            CREATE OR REPLACE FUNCTION game_match_draw() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                IF NOT EXISTS (SELECT FROM game_details d JOIN draw_requests q ON q.gacha_version_id=d.version_id
                    AND q.probability_version_id=d.probability_id JOIN draw_results r ON r.draw_request_id=q.id
                    JOIN user_prizes u ON u.draw_result_id=r.id
                    JOIN catalog_gacha_version_prizes vp ON vp.id=r.gacha_version_prize_id
                    WHERE d.id=NEW.detail_id AND d.parent_id=NEW.parent_id AND d.available AND d.price_points=NEW.bet
                    AND q.id=NEW.draw_request_id AND r.id=NEW.draw_result_id AND u.id=NEW.user_prize_id
                    AND q.user_id=NEW.user_id AND r.user_id=NEW.user_id AND u.user_id=NEW.user_id
                    AND NEW.score=u.exchange_point_snapshot AND NEW.grade_label IS NOT DISTINCT FROM r.grade_label
                    AND vp.game_rank=NEW.rank_index+1 AND q.status='completed' AND r.consumed_points=NEW.bet)
                THEN RAISE EXCEPTION 'Game draw ownership mismatch'; END IF;
                RETURN NEW;
            END $$;
            CREATE TRIGGER game_match BEFORE INSERT ON game_rounds FOR EACH ROW EXECUTE FUNCTION game_match_draw();
            CREATE TRIGGER immutable BEFORE UPDATE OR DELETE ON game_rounds FOR EACH ROW EXECUTE FUNCTION game_immutable();

            CREATE TABLE game_recovery (
                round_id uuid PRIMARY KEY REFERENCES game_rounds, checked_at timestamptz, win_coin bigint, multiplier double precision,
                mismatch boolean NOT NULL DEFAULT false, action text CHECK(action IN ('keep','convert')),
                ended boolean NOT NULL DEFAULT false, CHECK(action IS NULL OR ended)
            );
            CREATE TABLE game_actions (
                round_id uuid NOT NULL REFERENCES game_rounds, request_id varchar(64) NOT NULL,
                action text NOT NULL CHECK(action IN ('keep','convert')), state text NOT NULL CHECK(state IN ('pending','done','skipped')),
                reason text, token uuid, lease_until timestamptz, accepted_at timestamptz NOT NULL, finalized_at timestamptz,
                exchange_id uuid UNIQUE REFERENCES prize_exchange_requests(public_id),
                PRIMARY KEY(round_id,request_id), CHECK((state='pending')=(token IS NOT NULL)
                    AND (state='pending')=(finalized_at IS NULL) AND (state<>'pending' OR (action='convert' AND lease_until IS NOT NULL))
                    AND (state='done' AND action='convert')=(exchange_id IS NOT NULL))
            );
            CREATE UNIQUE INDEX game_exclusive_action ON game_actions(round_id) WHERE state IN ('pending','done');
            CREATE TABLE game_mismatches (
                id bigserial PRIMARY KEY, parent_id uuid NOT NULL REFERENCES game_parents,
                operation text NOT NULL, fingerprint char(64) NOT NULL, created_at timestamptz NOT NULL DEFAULT clock_timestamp()
            );
            CREATE TABLE game_probes (
                id uuid PRIMARY KEY, parent_id uuid NOT NULL REFERENCES game_parents, user_id bigint NOT NULL REFERENCES users,
                mode text NOT NULL, tier_id uuid, prize_id uuid, seed integer, active boolean NOT NULL DEFAULT true
            );
            CREATE INDEX game_probes_active ON game_probes(parent_id,user_id) WHERE active;
            CREATE TABLE game_fixed_wins (
                round_id uuid PRIMARY KEY REFERENCES game_rounds, probe_id uuid NOT NULL REFERENCES game_probes
            );
            CREATE TRIGGER immutable BEFORE UPDATE OR DELETE ON game_fixed_wins FOR EACH ROW EXECUTE FUNCTION game_immutable();
            SQL);
    }

    public function down(): void
    {
        throw new LogicException('Retain game rounds and use a forward correction.');
    }
};
