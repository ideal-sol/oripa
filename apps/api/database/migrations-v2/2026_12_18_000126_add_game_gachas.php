<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Support\Facades\DB;

return new class extends Migration
{
    public function up(): void
    {
        DB::unprepared(<<<'SQL'
            CREATE TABLE game_products (
                id uuid PRIMARY KEY, key text UNIQUE NOT NULL CHECK (key ~ '^[a-z0-9-]{1,32}$'), name varchar(191) NOT NULL
            );
            CREATE TABLE game_builds (
                id uuid PRIMARY KEY, game_id uuid NOT NULL REFERENCES game_products, version text NOT NULL,
                CHECK (version ~ '^[0-9A-Za-z._-]{1,32}$' AND version NOT IN ('.','..')),
                interface_versions integer[] NOT NULL CHECK (cardinality(interface_versions)>0 AND array_ndims(interface_versions)=1
                    AND array_position(interface_versions,NULL) IS NULL AND 0 < ALL(interface_versions)),
                enabled boolean NOT NULL DEFAULT true, revision integer NOT NULL DEFAULT 1,
                memo varchar(2000), registered_by uuid NOT NULL REFERENCES admins(public_id), created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
                UNIQUE(game_id,version)
            );
            CREATE TABLE game_parents (
                id uuid PRIMARY KEY, revision integer NOT NULL DEFAULT 1, title varchar(191) NOT NULL,
                description text, notices text, presentation_asset_id uuid NOT NULL REFERENCES catalog_presentation_assets(public_id),
                category_id uuid REFERENCES catalog_categories(public_id), daily_limit integer NOT NULL CHECK (daily_limit>=0),
                publish_start_at timestamptz NOT NULL, publish_end_at timestamptz CHECK(publish_end_at>publish_start_at),
                paused boolean NOT NULL DEFAULT false, ended boolean NOT NULL DEFAULT false,
                current_id uuid, source_id uuid, build_id uuid REFERENCES game_builds,
                rank_ids jsonb NOT NULL CHECK(jsonb_array_length(rank_ids)=6)
            );
            CREATE TABLE game_tags (
                parent_id uuid NOT NULL REFERENCES game_parents, tag_id uuid NOT NULL REFERENCES catalog_tags(public_id),
                PRIMARY KEY(parent_id,tag_id)
            );
            ALTER TABLE catalog_gachas DROP CONSTRAINT catalog_gacha_type_check,
                ADD COLUMN game_parent_id uuid REFERENCES game_parents,
                ADD CONSTRAINT catalog_gacha_type_check CHECK (gacha_type::text IN ('standard','login_daily','signup_once','game')
                    AND (gacha_type='game')=(game_parent_id IS NOT NULL)
                    AND (gacha_type<>'game' OR (state='draft' AND management_status='draft' AND published_version_id IS NULL
                        AND first_published_at IS NULL AND purchase_right_closed_at IS NULL AND active_draw_state_id IS NULL))),
                ADD UNIQUE(game_parent_id,id);

            ALTER TABLE catalog_gacha_version_prizes ADD COLUMN game_rank smallint CHECK(game_rank BETWEEN 1 AND 6),
                ADD COLUMN game_csv_row integer CHECK(game_csv_row >= 2);
            CREATE TABLE game_sets (
                version_id bigint PRIMARY KEY REFERENCES catalog_gacha_versions, probability_id bigint NOT NULL UNIQUE REFERENCES catalog_probability_versions,
                rank_ids jsonb NOT NULL CHECK(jsonb_array_length(rank_ids)=6),
                rank_revisions jsonb NOT NULL CHECK(jsonb_array_length(rank_revisions)=6),
                ranks jsonb NOT NULL CHECK(jsonb_array_length(ranks)=6),
                prize_count smallint NOT NULL CHECK(prize_count BETWEEN 1 AND 200), return_percent text NOT NULL,
                UNIQUE(version_id,probability_id)
            );
            CREATE TABLE game_candidates (
                parent_id uuid NOT NULL, gacha_id bigint PRIMARY KEY, version_id bigint REFERENCES game_sets,
                price_points integer NOT NULL CHECK(price_points>0), sort_order integer NOT NULL CHECK(sort_order>=0),
                available boolean NOT NULL, FOREIGN KEY(parent_id,gacha_id) REFERENCES catalog_gachas(game_parent_id,id)
            );
            CREATE INDEX game_candidates_parent ON game_candidates(parent_id);
            CREATE TABLE game_releases (
                id uuid PRIMARY KEY, parent_id uuid NOT NULL REFERENCES game_parents, build_id uuid NOT NULL REFERENCES game_builds,
                rank_ids jsonb NOT NULL, rank_revisions jsonb NOT NULL, tier_count integer NOT NULL CHECK(tier_count BETWEEN 1 AND 20),
                created_at timestamptz NOT NULL DEFAULT clock_timestamp(), UNIQUE(parent_id,id)
            );
            ALTER TABLE game_parents ADD FOREIGN KEY(id,current_id) REFERENCES game_releases(parent_id,id),
                ADD FOREIGN KEY(id,source_id) REFERENCES game_releases(parent_id,id);
            CREATE TABLE game_details (
                id uuid PRIMARY KEY, parent_id uuid NOT NULL, release_id uuid NOT NULL, gacha_id bigint NOT NULL,
                version_id bigint NOT NULL, probability_id bigint NOT NULL, price_points integer NOT NULL CHECK(price_points>0),
                sort_order integer NOT NULL, available boolean NOT NULL,
                FOREIGN KEY(version_id,probability_id) REFERENCES game_sets(version_id,probability_id),
                FOREIGN KEY(parent_id,release_id) REFERENCES game_releases(parent_id,id),
                FOREIGN KEY(parent_id,gacha_id) REFERENCES catalog_gachas(game_parent_id,id),
                UNIQUE(release_id,gacha_id), UNIQUE(release_id,price_points)
            );
            CREATE TABLE game_schedules (
                id uuid PRIMARY KEY, parent_id uuid NOT NULL, release_id uuid NOT NULL UNIQUE, expected_id uuid,
                scheduled_at timestamptz NOT NULL, status text NOT NULL CHECK(status IN ('scheduled','processing','completed','cancelled','expired')),
                claim_token uuid, lease_expires_at timestamptz, reason text,
                FOREIGN KEY(parent_id,release_id) REFERENCES game_releases(parent_id,id),
                FOREIGN KEY(parent_id,expected_id) REFERENCES game_releases(parent_id,id),
                CHECK ((status='processing')=(claim_token IS NOT NULL AND lease_expires_at IS NOT NULL))
            );
            CREATE UNIQUE INDEX game_one_schedule ON game_schedules(parent_id) WHERE status IN ('scheduled','processing');
            CREATE INDEX game_due ON game_schedules(scheduled_at) WHERE status IN ('scheduled','processing');
            CREATE TABLE game_events (
                id bigserial PRIMARY KEY, parent_id uuid REFERENCES game_parents, actor uuid REFERENCES admins(public_id),
                action text NOT NULL, detail text NOT NULL, created_at timestamptz NOT NULL DEFAULT clock_timestamp()
            );
            CREATE INDEX game_events_parent ON game_events(parent_id,id);
            -- A finalized tier stays a physical inventory reference after a replacement.
            CREATE INDEX game_detail_version ON game_details(version_id);
            CREATE OR REPLACE FUNCTION game_banner_used(banner bigint, external_key text)
            RETURNS boolean LANGUAGE sql STABLE AS $$
                SELECT EXISTS (
                    SELECT FROM game_details d
                    JOIN catalog_gacha_version_prizes vp ON vp.gacha_version_id=d.version_id
                    JOIN catalog_prizes p ON p.id=vp.prize_id
                    WHERE p.external_id=external_key OR vp.presentation_asset_id IN (
                        SELECT link.presentation_asset_id FROM content_versions v
                        JOIN content_version_assets link ON link.content_version_id=v.id
                        WHERE v.banner_id=banner AND link.usage_type='image'
                    )
                )
            $$;
            -- SHARE locks cover the gap where an exchange-only prize or image link does not exist yet.
            -- Writers take the corresponding exclusive lock, always external ID before image.
            -- Cap lock objects even with 20 x 200 unique prizes. Hash collisions only serialize
            -- writers, all business checks below compare the actual IDs.
            CREATE OR REPLACE FUNCTION game_lock_bucket(key text) RETURNS integer LANGUAGE sql IMMUTABLE STRICT AS $$
                SELECT hashtext(key) & 1023
            $$;
            CREATE OR REPLACE FUNCTION game_card_conflicts(cards jsonb, protect boolean)
            RETURNS TABLE(external_key text, image bigint) LANGUAGE plpgsql AS $$
            BEGIN
                IF protect THEN
                    PERFORM pg_advisory_xact_lock_shared(12601,k) FROM (
                        SELECT DISTINCT game_lock_bucket(c.ext) k FROM jsonb_to_recordset(cards) c(ext text)
                    ) ids ORDER BY k;
                    PERFORM pg_advisory_xact_lock_shared(12602,k) FROM (
                        SELECT DISTINCT game_lock_bucket(c.img::text) k FROM jsonb_to_recordset(cards) c(img bigint)
                    ) images ORDER BY k;
                END IF;
                -- Read again after waiting. Inventory excludes IDs across ALL banners and prize rows.
                RETURN QUERY
                SELECT c.ext,c.img FROM jsonb_to_recordset(cards) c(ext text,img bigint)
                WHERE NOT EXISTS (SELECT FROM content_banners b WHERE b.external_id=c.ext AND b.status<>'archived')
                   OR EXISTS (SELECT FROM content_banners b WHERE b.external_id=c.ext AND b.exchange_only)
                   OR EXISTS (SELECT FROM catalog_prizes p WHERE p.external_id=c.ext AND p.exchange_only)
                   OR EXISTS (
                        SELECT FROM content_version_assets a
                        JOIN content_versions v ON v.id=a.content_version_id
                        JOIN content_banners b ON b.id=v.banner_id
                        WHERE a.usage_type='image' AND a.presentation_asset_id=c.img AND b.exchange_only
                   );
            END; $$;

            CREATE OR REPLACE FUNCTION game_live_prize(ext text, img bigint)
            RETURNS boolean LANGUAGE sql STABLE AS $$
                SELECT EXISTS (
                    SELECT FROM game_parents g
                    JOIN game_details d ON d.parent_id=g.id
                    JOIN catalog_gacha_version_prizes vp ON vp.gacha_version_id=d.version_id
                    JOIN catalog_prizes p ON p.id=vp.prize_id
                    WHERE NOT g.ended AND (p.external_id=ext OR vp.presentation_asset_id=img)
                      AND (g.current_id=d.release_id OR EXISTS (
                          SELECT FROM game_schedules s WHERE s.release_id=d.release_id
                          AND s.status IN ('scheduled','processing')
                      ))
                )
            $$;

            CREATE OR REPLACE FUNCTION game_guard_exchange_id() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                PERFORM pg_advisory_xact_lock(12601,game_lock_bucket(NEW.external_id));
                IF game_banner_used(NULL,NEW.external_id) THEN
                    RAISE EXCEPTION 'Game prize cannot be exchange only';
                END IF;
                RETURN NEW;
            END; $$;
            CREATE TRIGGER game_exchange_guard BEFORE INSERT OR UPDATE OF exchange_only,external_id
                ON catalog_prizes FOR EACH ROW WHEN (NEW.exchange_only AND NEW.external_id IS NOT NULL)
                EXECUTE FUNCTION game_guard_exchange_id();
            CREATE TRIGGER game_exchange_guard BEFORE INSERT OR UPDATE OF exchange_only,external_id
                ON content_banners FOR EACH ROW WHEN (NEW.exchange_only AND NEW.external_id IS NOT NULL)
                EXECUTE FUNCTION game_guard_exchange_id();

            CREATE OR REPLACE FUNCTION game_guard_banner() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                IF OLD.external_id IS NOT NULL AND OLD.status<>'archived' AND
                   (TG_OP='DELETE' OR NEW.external_id IS DISTINCT FROM OLD.external_id OR NEW.status='archived') THEN
                    PERFORM pg_advisory_xact_lock(12601,game_lock_bucket(OLD.external_id));
                    IF game_live_prize(OLD.external_id,NULL) THEN
                        RAISE EXCEPTION 'Game requires this banner ID';
                    END IF;
                END IF;
                IF TG_OP='DELETE' THEN RETURN OLD; END IF;
                IF NEW.exchange_only IS DISTINCT FROM OLD.exchange_only THEN
                    PERFORM pg_advisory_xact_lock(12602,k) FROM (
                        SELECT DISTINCT game_lock_bucket(a.presentation_asset_id::text) k FROM content_versions v
                        JOIN content_version_assets a ON a.content_version_id=v.id
                        WHERE v.banner_id=OLD.id AND a.usage_type='image'
                    ) images ORDER BY k;
                    IF game_banner_used(OLD.id, OLD.external_id) THEN
                        RAISE EXCEPTION 'Game prize classification is immutable';
                    END IF;
                END IF;
                RETURN NEW;
            END; $$;
            CREATE TRIGGER game_identity_guard BEFORE DELETE OR UPDATE OF exchange_only,external_id,status
                ON content_banners FOR EACH ROW EXECUTE FUNCTION game_guard_banner();

            CREATE OR REPLACE FUNCTION game_image_in_use(img bigint) RETURNS boolean LANGUAGE plpgsql AS $$
            BEGIN
                PERFORM pg_advisory_xact_lock(12602,game_lock_bucket(img::text));
                -- Even a cancelled release retains the physical image in its frozen prize version.
                RETURN EXISTS (
                    SELECT FROM game_details d
                    JOIN catalog_gacha_version_prizes vp ON vp.gacha_version_id=d.version_id
                    WHERE vp.presentation_asset_id=img
                );
            END; $$;
            CREATE OR REPLACE FUNCTION game_guard_image() RETURNS trigger LANGUAGE plpgsql AS $$
            DECLARE excluded boolean;
            BEGIN
                SELECT b.exchange_only INTO excluded FROM content_versions v
                JOIN content_banners b ON b.id=v.banner_id WHERE v.id=NEW.content_version_id FOR SHARE OF b;
                IF excluded AND game_image_in_use(NEW.presentation_asset_id) THEN
                    RAISE EXCEPTION 'Game requires this physical image';
                END IF;
                RETURN NEW;
            END; $$;
            CREATE TRIGGER game_image_guard BEFORE INSERT OR UPDATE OF usage_type,presentation_asset_id,content_version_id
                ON content_version_assets FOR EACH ROW WHEN (NEW.usage_type='image') EXECUTE FUNCTION game_guard_image();

            CREATE OR REPLACE FUNCTION game_rank_mapping_valid(ids jsonb, revisions jsonb)
            RETURNS boolean LANGUAGE sql STABLE AS $$
                SELECT jsonb_array_length(ids)=6 AND (revisions IS NULL OR jsonb_array_length(revisions)=6)
                    AND count(DISTINCT m.id)=6
                FROM jsonb_array_elements_text(ids) WITH ORDINALITY a(uid,pos)
                JOIN catalog_rank_masters m ON m.public_id=a.uid::uuid AND m.status='active'
                JOIN catalog_rank_master_revisions r ON r.rank_master_id=m.id AND r.id=
                    CASE WHEN revisions IS NULL THEN m.current_revision_id ELSE (revisions->>(a.pos::int-1))::bigint END
            $$;
            CREATE OR REPLACE FUNCTION game_guard_mapping() RETURNS trigger LANGUAGE plpgsql AS $$
            DECLARE revisions jsonb;
            BEGIN
                IF TG_TABLE_NAME<>'game_parents' THEN revisions:=NEW.rank_revisions; END IF;
                PERFORM 1 FROM catalog_rank_masters
                    WHERE public_id IN (SELECT value::uuid FROM jsonb_array_elements_text(NEW.rank_ids))
                    ORDER BY id FOR SHARE;
                IF NOT game_rank_mapping_valid(NEW.rank_ids,revisions) THEN
                    RAISE EXCEPTION 'Invalid game rank mapping';
                END IF;
                RETURN NEW;
            END; $$;
            CREATE TRIGGER game_parent_ranks BEFORE INSERT OR UPDATE OF rank_ids ON game_parents
                FOR EACH ROW EXECUTE FUNCTION game_guard_mapping();
            CREATE TRIGGER game_set_ranks BEFORE INSERT ON game_sets FOR EACH ROW EXECUTE FUNCTION game_guard_mapping();
            CREATE TRIGGER game_release_ranks BEFORE INSERT ON game_releases FOR EACH ROW EXECUTE FUNCTION game_guard_mapping();

            CREATE OR REPLACE FUNCTION game_rank_used(master bigint, confirmed_only boolean)
            RETURNS boolean LANGUAGE sql STABLE AS $$
                SELECT EXISTS (
                    SELECT FROM catalog_rank_masters m WHERE m.id=master AND (
                        EXISTS (SELECT FROM game_releases r WHERE r.rank_ids @> jsonb_build_array(m.public_id))
                        OR (NOT confirmed_only AND EXISTS (
                            SELECT FROM game_parents p WHERE NOT p.ended AND (
                                p.rank_ids @> jsonb_build_array(m.public_id) OR EXISTS (
                                    SELECT FROM game_candidates c JOIN game_sets s ON s.version_id=c.version_id
                                    WHERE c.parent_id=p.id AND s.rank_ids @> jsonb_build_array(m.public_id)
                                )
                            )
                        ))
                    )
                ) OR EXISTS (
                    SELECT FROM catalog_gacha_ranks gr
                    JOIN catalog_gacha_version_prizes vp ON vp.gacha_rank_id=gr.id
                    WHERE gr.rank_master_id=master AND vp.game_rank IS NOT NULL
                      AND (NOT confirmed_only OR EXISTS (
                          SELECT FROM game_details d WHERE d.version_id=vp.gacha_version_id
                      ))
                )
            $$;
            CREATE OR REPLACE FUNCTION game_guard_rank() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                IF OLD.status='active' AND NEW.status='inactive' AND game_rank_used(OLD.id,false) THEN
                    RAISE EXCEPTION 'Game prize rank cannot be made inactive';
                END IF;
                RETURN NEW;
            END; $$;
            CREATE TRIGGER game_rank_guard BEFORE UPDATE OF status ON catalog_rank_masters
                FOR EACH ROW EXECUTE FUNCTION game_guard_rank();

            CREATE OR REPLACE FUNCTION game_parent_uses(resource text, ref uuid)
            RETURNS boolean LANGUAGE sql STABLE AS $$
                SELECT EXISTS (
                    SELECT FROM game_parents p
                    WHERE NOT p.ended AND (p.current_id IS NOT NULL OR EXISTS (
                        SELECT FROM game_schedules s WHERE s.parent_id=p.id AND s.status IN ('scheduled','processing')
                    )) AND CASE resource
                        WHEN 'catalog_categories' THEN p.category_id=ref
                        WHEN 'catalog_tags' THEN EXISTS (SELECT FROM game_tags t WHERE t.parent_id=p.id AND t.tag_id=ref)
                        WHEN 'catalog_presentation_assets' THEN p.presentation_asset_id=ref
                    END
                )
            $$;
            CREATE OR REPLACE FUNCTION game_guard_parent_master() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                IF game_parent_uses(TG_TABLE_NAME,OLD.public_id) THEN
                    RAISE EXCEPTION 'Game parent requires a visible reference';
                END IF;
                RETURN NEW;
            END; $$;
            CREATE TRIGGER game_parent_guard BEFORE UPDATE ON catalog_presentation_assets FOR EACH ROW
                WHEN (NOT NEW.is_public OR NEW.archived_at IS NOT NULL OR NEW.media_type <> 'image')
                EXECUTE FUNCTION game_guard_parent_master();
            CREATE TRIGGER game_parent_guard BEFORE UPDATE ON catalog_categories FOR EACH ROW
                WHEN (NOT NEW.is_visible OR NEW.archived_at IS NOT NULL) EXECUTE FUNCTION game_guard_parent_master();
            CREATE TRIGGER game_parent_guard BEFORE UPDATE ON catalog_tags FOR EACH ROW
                WHEN (NOT NEW.is_visible OR NEW.archived_at IS NOT NULL) EXECUTE FUNCTION game_guard_parent_master();

            CREATE OR REPLACE FUNCTION game_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                RAISE EXCEPTION 'Immutable game record';
            END; $$;
            CREATE TRIGGER immutable BEFORE UPDATE OR DELETE ON game_products FOR EACH ROW EXECUTE FUNCTION game_immutable();
            CREATE TRIGGER immutable BEFORE UPDATE OF id,game_id,version,interface_versions,registered_by,created_at OR DELETE ON game_builds FOR EACH ROW EXECUTE FUNCTION game_immutable();
            CREATE TRIGGER immutable BEFORE UPDATE OF id OR DELETE ON game_parents FOR EACH ROW EXECUTE FUNCTION game_immutable();
            CREATE TRIGGER immutable_game_parent BEFORE UPDATE OF game_parent_id ON catalog_gachas
                FOR EACH ROW WHEN (OLD.game_parent_id IS DISTINCT FROM NEW.game_parent_id) EXECUTE FUNCTION game_immutable();
            CREATE TRIGGER immutable BEFORE UPDATE OR DELETE ON game_sets FOR EACH ROW EXECUTE FUNCTION game_immutable();
            CREATE TRIGGER immutable BEFORE UPDATE OR DELETE ON game_releases FOR EACH ROW EXECUTE FUNCTION game_immutable();
            CREATE TRIGGER immutable BEFORE UPDATE OR DELETE ON game_details FOR EACH ROW EXECUTE FUNCTION game_immutable();
            CREATE TRIGGER immutable BEFORE UPDATE OR DELETE ON game_events FOR EACH ROW EXECUTE FUNCTION game_immutable();
            CREATE OR REPLACE FUNCTION game_release_complete() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                IF (SELECT count(*) FROM game_details WHERE release_id=NEW.id) <> NEW.tier_count THEN
                    RAISE EXCEPTION 'Incomplete game release';
                END IF;
                RETURN NULL;
            END; $$;
            CREATE CONSTRAINT TRIGGER game_complete AFTER INSERT ON game_releases DEFERRABLE INITIALLY DEFERRED
                FOR EACH ROW EXECUTE FUNCTION game_release_complete();
            CREATE OR REPLACE FUNCTION game_detail_guard() RETURNS trigger LANGUAGE plpgsql AS $$
            DECLARE r game_releases%ROWTYPE;
            BEGIN
                SELECT * INTO STRICT r FROM game_releases WHERE id=NEW.release_id FOR UPDATE;
                IF EXISTS (
                    SELECT FROM game_card_conflicts((
                        SELECT jsonb_agg(jsonb_build_object('ext',p.external_id,'img',vp.presentation_asset_id))
                        FROM catalog_gacha_version_prizes vp JOIN catalog_prizes p ON p.id=vp.prize_id
                        WHERE vp.gacha_version_id=NEW.version_id
                    ),true)
                ) THEN RAISE EXCEPTION 'Game prize reference conflict'; END IF;
                IF (SELECT count(*) FROM game_details WHERE release_id=r.id) >= r.tier_count OR NOT EXISTS (
                    SELECT FROM catalog_gacha_versions v JOIN game_sets s ON s.version_id=v.id
                    WHERE v.id=NEW.version_id AND v.gacha_id=NEW.gacha_id AND v.price_points=NEW.price_points
                      AND v.status='published' AND v.published_probability_version_id=NEW.probability_id
                      AND s.rank_ids=r.rank_ids AND s.rank_revisions=r.rank_revisions
                ) THEN RAISE EXCEPTION 'Invalid game detail'; END IF;
                RETURN NEW;
            END; $$;
            CREATE TRIGGER validate_game_detail BEFORE INSERT ON game_details FOR EACH ROW EXECUTE FUNCTION game_detail_guard();

            CREATE OR REPLACE FUNCTION game_validate_probability(vid bigint,pid bigint) RETURNS void LANGUAGE plpgsql AS $$
            DECLARE sid bigint;
            DECLARE n bigint;
            BEGIN
                SELECT id INTO STRICT sid FROM catalog_probability_stages WHERE probability_version_id=pid;
                SELECT count(*) INTO n FROM catalog_gacha_version_prizes WHERE gacha_version_id=vid;
                IF n NOT BETWEEN 1 AND 200 OR NOT EXISTS (
                    SELECT FROM catalog_probability_stages WHERE id=sid AND code='__game_fixed_v1'
                      AND condition_type='sold_count' AND min_draw_number=1 AND max_draw_number IS NULL
                ) OR EXISTS (SELECT FROM catalog_minimum_guarantees WHERE probability_stage_id=sid)
                OR NOT EXISTS (
                    SELECT FROM catalog_probability_entries e
                    LEFT JOIN catalog_gacha_version_prizes p ON p.id=e.gacha_version_prize_id AND p.gacha_version_id=vid
                    WHERE e.probability_stage_id=sid
                    HAVING count(*)=n AND count(DISTINCT p.id)=n AND sum(e.rate_units)=1000000000000
                       AND bool_and(e.rate_units>0 AND e.result_type='prize' AND e.point_amount IS NULL)
                ) THEN RAISE EXCEPTION 'Invalid game probability'; END IF;
            END; $$;

            CREATE OR REPLACE FUNCTION game_validate_set() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                IF NOT EXISTS (
                    SELECT FROM catalog_probability_versions b
                    JOIN catalog_gacha_versions v ON v.id=b.gacha_version_id
                    JOIN catalog_gachas g ON g.id=v.gacha_id
                    WHERE b.id=NEW.probability_id AND v.id=NEW.version_id AND g.gacha_type='game'
                ) THEN RAISE EXCEPTION 'Invalid game set'; END IF;
                PERFORM game_validate_probability(NEW.version_id,NEW.probability_id);
                RETURN NEW;
            END; $$;
            CREATE TRIGGER validate_game_set BEFORE INSERT ON game_sets FOR EACH ROW EXECUTE FUNCTION game_validate_set();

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
                        OR NEW.minimum_exchange_points IS NOT NULL OR NEW.member_rank_mode <> 'none'
                        OR NEW.audience_code <> 'all_users' OR NEW.purchase_count_mode <> 'none'
                        OR NEW.purchase_amount_mode <> 'none' OR NEW.purchase_right_unit_amount IS NOT NULL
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

            CREATE OR REPLACE FUNCTION v2_catalog_validate_gacha_inventory_capacity()
             RETURNS trigger
             LANGUAGE plpgsql
            AS $function$
                DECLARE version_id bigint;
                DECLARE capacity bigint;
                DECLARE kind text;
                DECLARE snapshot_total numeric;
                DECLARE operational_total numeric;
                BEGIN
                    IF TG_TABLE_NAME = 'catalog_gacha_versions' THEN version_id := NEW.id;
                    ELSIF TG_TABLE_NAME = 'catalog_gacha_version_prizes' THEN version_id := NEW.gacha_version_id;
                    ELSE SELECT gacha_version_id INTO version_id FROM catalog_gacha_version_prizes WHERE id = NEW.gacha_version_prize_id;
                    END IF;
                    IF version_id IS NULL THEN RETURN NULL; END IF;
                    SELECT version.total_count, gacha.gacha_type INTO capacity, kind
                    FROM catalog_gacha_versions version JOIN catalog_gachas gacha ON gacha.id = version.gacha_id
                    WHERE version.id = version_id FOR UPDATE OF version;
                    IF kind IN ('login_daily', 'signup_once', 'game') THEN
                        IF capacity IS NOT NULL THEN RAISE EXCEPTION 'Login Gacha has no total count'; END IF;
                        RETURN NULL;
                    END IF;
                    IF kind IS DISTINCT FROM 'standard' OR capacity IS NULL OR capacity <= 0 THEN
                        RAISE EXCEPTION 'Standard Gacha requires positive capacity';
                    END IF;
                    SELECT COALESCE(SUM(initial_inventory), 0) INTO snapshot_total
                    FROM catalog_gacha_version_prizes WHERE gacha_version_id = version_id;
                    SELECT COALESCE(SUM(inventory.total_quantity), 0) INTO operational_total
                    FROM prize_inventories inventory JOIN catalog_gacha_version_prizes relation ON relation.id = inventory.gacha_version_prize_id
                    WHERE relation.gacha_version_id = version_id;
                    IF snapshot_total > capacity OR operational_total > capacity THEN
                        RAISE EXCEPTION 'Aggregate Gacha Prize inventory cannot exceed total count';
                    END IF;
                    RETURN NULL;
                END;
                $function$;

            CREATE OR REPLACE FUNCTION v2_login_guard_mutation()
             RETURNS trigger
             LANGUAGE plpgsql
            AS $function$
                DECLARE parent_id bigint;
                DECLARE parent catalog_gachas%ROWTYPE;
                DECLARE row_data jsonb;
                BEGIN
                    row_data := CASE WHEN TG_OP = 'DELETE' THEN to_jsonb(OLD) ELSE to_jsonb(NEW) END;
                    IF TG_TABLE_NAME = 'catalog_gachas' THEN parent_id := OLD.id;
                    ELSIF TG_TABLE_NAME IN ('catalog_prizes', 'catalog_gacha_ranks', 'catalog_gacha_tags') THEN parent_id := (row_data->>'gacha_id')::bigint;
                    ELSIF TG_TABLE_NAME = 'catalog_gacha_rank_video_revisions' THEN
                        SELECT gacha_id INTO parent_id FROM catalog_gacha_ranks WHERE id = (row_data->>'gacha_rank_id')::bigint;
                    ELSIF TG_TABLE_NAME = 'prize_inventories' THEN
                        SELECT version.gacha_id INTO parent_id FROM catalog_gacha_version_prizes relation
                        JOIN catalog_gacha_versions version ON version.id = relation.gacha_version_id
                        WHERE relation.id = (row_data->>'gacha_version_prize_id')::bigint;
                    ELSE
                        SELECT gacha_id INTO parent_id FROM catalog_gacha_versions WHERE id = (row_data->>'gacha_version_id')::bigint;
                    END IF;
                    SELECT * INTO parent FROM catalog_gachas WHERE id = parent_id FOR UPDATE;
                    IF parent.gacha_type NOT IN ('login_daily','signup_once') OR parent.id IS NULL THEN
                        RETURN CASE WHEN TG_OP = 'DELETE' THEN OLD ELSE NEW END;
                    END IF;
                    IF TG_TABLE_NAME IN ('catalog_gacha_tags', 'catalog_gacha_version_tags') THEN
                        RAISE EXCEPTION 'Login Gacha has no Tags';
                    END IF;
                    IF TG_TABLE_NAME = 'catalog_prizes' AND TG_OP <> 'DELETE' THEN
                        IF NEW.shipping_only OR EXISTS (
                            SELECT 1 FROM catalog_gacha_versions version WHERE version.gacha_id = parent.id
                            AND version.archived_at IS NULL AND parent.gacha_type = 'login_daily'
                            AND NEW.exchange_points < version.minimum_exchange_points
                        ) THEN
                            RAISE EXCEPTION 'Login Prize cannot be shipping-only or below its minimum exchange value';
                        END IF;
                    END IF;
                    IF TG_TABLE_NAME = 'catalog_gacha_ranks' AND TG_OP <> 'DELETE' THEN
                        IF NEW.preferred_rank_revision_id IS NOT NULL
                           AND NOT EXISTS (SELECT 1 FROM catalog_rank_master_revisions WHERE id = NEW.preferred_rank_revision_id AND rank_master_id = NEW.rank_master_id) THEN
                            RAISE EXCEPTION 'Rank revision must belong to its Master';
                        END IF;
                    END IF;
                    IF parent.first_published_at IS NOT NULL THEN
                        IF TG_TABLE_NAME = 'catalog_gachas' THEN
                            IF TG_OP = 'DELETE' OR
                               (NEW.code, NEW.slug, NEW.category_id, NEW.current_title, NEW.current_description, NEW.current_notices,
                                NEW.current_presentation_asset_id, NEW.current_publish_start_at, NEW.current_publish_end_at)
                               IS DISTINCT FROM
                               (OLD.code, OLD.slug, OLD.category_id, OLD.current_title, OLD.current_description, OLD.current_notices,
                                OLD.current_presentation_asset_id, OLD.current_publish_start_at, OLD.current_publish_end_at) THEN
                                RAISE EXCEPTION 'Published login Gacha content is immutable';
                            END IF;
                        ELSIF TG_TABLE_NAME = 'catalog_prizes' AND TG_OP = 'UPDATE' THEN
                            IF OLD.external_id IS NOT NULL OR NEW.external_id IS NULL
                               OR NEW.external_id !~ '^[A-Za-z0-9._-]{1,64}$'
                               OR NEW.revision IS DISTINCT FROM OLD.revision + 1
                               OR (to_jsonb(NEW) - ARRAY['external_id', 'revision', 'updated_at'])
                                  IS DISTINCT FROM (to_jsonb(OLD) - ARRAY['external_id', 'revision', 'updated_at']) THEN
                                RAISE EXCEPTION 'Published login Gacha configuration is immutable';
                            END IF;
                        ELSIF TG_TABLE_NAME = 'catalog_gacha_rank_video_revisions' AND TG_OP = 'INSERT' THEN
                            RETURN NEW;
                        ELSIF TG_TABLE_NAME = 'catalog_gacha_ranks' AND TG_OP = 'UPDATE' THEN
                            IF NEW.current_video_revision_id IS NULL
                               OR NEW.current_video_revision_id IS NOT DISTINCT FROM OLD.current_video_revision_id
                               OR NEW.revision IS DISTINCT FROM OLD.revision + 1
                               OR (to_jsonb(NEW) - ARRAY['current_video_revision_id', 'revision', 'updated_at'])
                                  IS DISTINCT FROM (to_jsonb(OLD) - ARRAY['current_video_revision_id', 'revision', 'updated_at']) THEN
                                RAISE EXCEPTION 'Only the published login rank video may change';
                            END IF;
                        ELSIF TG_TABLE_NAME = 'prize_inventories' THEN
                            IF parent.management_status <> 'published' OR TG_OP <> 'UPDATE' THEN
                                RAISE EXCEPTION 'Only Published login Gacha inventory may be adjusted';
                            END IF;
                        ELSE
                            RAISE EXCEPTION 'Published login Gacha configuration is immutable';
                        END IF;
                    END IF;
                    RETURN CASE WHEN TG_OP = 'DELETE' THEN OLD ELSE NEW END;
                END;
                $function$;

            CREATE OR REPLACE FUNCTION v2_login_guard_ownership()
             RETURNS trigger
             LANGUAGE plpgsql
            AS $function$
                BEGIN
                    IF to_jsonb(OLD)->TG_ARGV[0] IS DISTINCT FROM to_jsonb(NEW)->TG_ARGV[0]
                       AND EXISTS (SELECT 1 FROM catalog_gachas WHERE gacha_type IN ('login_daily','signup_once','game') AND id IN (
                            v2_login_owner(TG_TABLE_NAME, to_jsonb(OLD)), v2_login_owner(TG_TABLE_NAME, to_jsonb(NEW))
                       )) THEN
                        RAISE EXCEPTION 'Login composition ownership is immutable';
                    END IF;
                    RETURN NEW;
                END;
                $function$;

            CREATE OR REPLACE FUNCTION v2_probability_entry_precision_guard()
             RETURNS trigger
             LANGUAGE plpgsql
            AS $function$
                DECLARE kind text;
                BEGIN
                    SELECT gacha.gacha_type INTO STRICT kind FROM catalog_probability_stages stage
                    JOIN catalog_probability_versions probability ON probability.id = stage.probability_version_id
                    JOIN catalog_gacha_versions version ON version.id = probability.gacha_version_id
                    JOIN catalog_gachas gacha ON gacha.id = version.gacha_id WHERE stage.id = NEW.probability_stage_id;
                    IF (kind = 'standard' AND (NEW.rate_units IS NOT NULL OR NEW.probability_ppm IS NULL))
                       OR (kind IN ('login_daily','signup_once','game') AND (NEW.rate_units IS NULL OR NEW.probability_ppm IS NOT NULL OR NEW.result_type <> 'prize')) THEN
                        RAISE EXCEPTION 'Probability precision must match Canonical Gacha type';
                    END IF;
                    RETURN NEW;
                END;
                $function$;

            CREATE OR REPLACE FUNCTION v2_draw_guard_gacha_type()
             RETURNS trigger
             LANGUAGE plpgsql
            AS $function$
                DECLARE kind text;
                DECLARE version_row catalog_gacha_versions%ROWTYPE;
                DECLARE version_id bigint;
                BEGIN
                    IF TG_TABLE_NAME = 'draw_results' THEN
                        SELECT gacha_version_id INTO version_id FROM draw_requests WHERE id = NEW.draw_request_id;
                    ELSE
                        version_id := NEW.gacha_version_id;
                    END IF;
                    SELECT * INTO STRICT version_row FROM catalog_gacha_versions WHERE id = version_id;
                    SELECT gacha_type INTO STRICT kind FROM catalog_gachas WHERE id = version_row.gacha_id;
                    IF TG_TABLE_NAME = 'gacha_draw_states' THEN
                        IF NEW.gacha_id <> version_row.gacha_id OR NEW.total_count IS DISTINCT FROM version_row.total_count
                           OR (kind = 'standard' AND NEW.total_count IS NULL)
                           OR (kind IN ('login_daily','signup_once','game') AND (NEW.total_count IS NOT NULL OR NEW.status = 'sold_out')) THEN
                            RAISE EXCEPTION 'Draw state capacity must match Canonical Gacha type';
                        END IF;
                    ELSIF TG_TABLE_NAME = 'draw_requests' THEN
                        IF kind = 'standard' AND NEW.point_cost_total <= 0 THEN
                            RAISE EXCEPTION 'Standard Draw must consume positive points';
                        ELSIF kind IN ('login_daily','signup_once','game') AND (NEW.requested_count <> 1 OR NEW.is_qa_draw
                            OR NEW.point_cost_total <> version_row.price_points
                            OR NEW.point_back_total <> 0) THEN
                            RAISE EXCEPTION 'Login Draw is single and cannot use QA';
                        END IF;
                    ELSE
                        IF kind = 'standard' AND (NEW.consumed_points <= 0 OR NEW.random_value > 999999) THEN
                            RAISE EXCEPTION 'Standard Draw random value and cost retain existing semantics';
                        ELSIF kind IN ('login_daily','signup_once','game') AND (NEW.consumed_points <> version_row.price_points
                            OR NEW.result_type <> 'prize' OR NEW.request_sequence <> 1) THEN
                            RAISE EXCEPTION 'Login Draw result must match its economic snapshot';
                        END IF;
                    END IF;
                    RETURN NEW;
                END;
                $function$;

            CREATE OR REPLACE FUNCTION v2_catalog_validate_probability_publish()
             RETURNS trigger
             LANGUAGE plpgsql
            AS $function$
                DECLARE kind text;
                DECLARE stage_count bigint;
                DECLARE invalid_stage_count bigint;
                BEGIN
                    IF OLD.status = 'published' THEN RAISE EXCEPTION 'Published Probability Version is immutable'; END IF;
                    IF NEW.status = 'published' THEN
                        SELECT gacha.gacha_type INTO STRICT kind FROM catalog_gacha_versions version
                        JOIN catalog_gachas gacha ON gacha.id = version.gacha_id WHERE version.id = NEW.gacha_version_id;
                        IF kind = 'game' THEN
                            PERFORM game_validate_probability(NEW.gacha_version_id,NEW.id);
                        ELSIF kind IN ('login_daily', 'signup_once') THEN
                            PERFORM v2_login_validate_composition(NEW.gacha_version_id);
                        ELSE
                            SELECT COUNT(*) INTO stage_count FROM catalog_probability_stages WHERE probability_version_id = NEW.id;
                            IF stage_count = 0 THEN RAISE EXCEPTION 'Published Probability Version requires a Stage'; END IF;
                            SELECT COUNT(*) INTO invalid_stage_count FROM catalog_probability_stages stage
                            LEFT JOIN LATERAL (
                                SELECT COALESCE(SUM(entry.probability_ppm), 0) AS entry_total
                                FROM catalog_probability_entries entry WHERE entry.probability_stage_id = stage.id
                            ) entries ON true
                            LEFT JOIN catalog_minimum_guarantees guarantee ON guarantee.probability_stage_id = stage.id
                            WHERE stage.probability_version_id = NEW.id
                              AND (guarantee.id IS NULL OR entries.entry_total + guarantee.probability_ppm <> 1000000);
                            IF invalid_stage_count <> 0 THEN RAISE EXCEPTION 'Each Probability Stage must total 1000000 ppm'; END IF;
                        END IF;
                        NEW.published_at := COALESCE(NEW.published_at, CURRENT_TIMESTAMP);
                    END IF;
                    RETURN NEW;
                END;
                $function$;

            CREATE OR REPLACE FUNCTION v2_catalog_guard_canonical_prize_scope()
             RETURNS trigger
             LANGUAGE plpgsql
            AS $function$
                DECLARE canonical_gacha_id bigint;
                DECLARE canonical_rank_status text;
                DECLARE canonical_video_revision_id bigint;
                BEGIN
                    IF TG_OP = 'UPDATE'
                       AND NEW.gacha_rank_id IS DISTINCT FROM OLD.gacha_rank_id THEN
                        RAISE EXCEPTION 'Catalog Prize Gacha Rank is immutable';
                    END IF;
                    IF NEW.gacha_rank_id IS NOT NULL THEN
                        SELECT master.status
                          INTO canonical_rank_status
                        FROM catalog_gacha_ranks AS gacha_rank
                        JOIN catalog_rank_masters AS master
                          ON master.id = gacha_rank.rank_master_id
                        WHERE gacha_rank.id = NEW.gacha_rank_id
                        FOR UPDATE OF master;
                        SELECT gacha_rank.gacha_id, gacha_rank.current_video_revision_id
                          INTO canonical_gacha_id, canonical_video_revision_id
                        FROM catalog_gacha_ranks AS gacha_rank
                        WHERE gacha_rank.id = NEW.gacha_rank_id
                        FOR UPDATE;
                        IF canonical_gacha_id IS DISTINCT FROM NEW.gacha_id THEN
                            RAISE EXCEPTION 'Cross-Gacha canonical Prize relation is not allowed';
                        END IF;
                        IF canonical_rank_status IS DISTINCT FROM 'active' THEN
                            RAISE EXCEPTION 'Inactive Rank Masters cannot receive Prizes';
                        END IF;
                        IF canonical_video_revision_id IS NULL AND NOT EXISTS (
                            SELECT FROM catalog_gachas WHERE id=NEW.gacha_id AND gacha_type='game'
                        ) THEN
                            RAISE EXCEPTION 'Canonical Prizes require a Gacha Rank video';
                        END IF;
                    END IF;
                    RETURN NEW;
                END;
                $function$;

            CREATE OR REPLACE FUNCTION v2_catalog_guard_canonical_version_prize_scope()
             RETURNS trigger
             LANGUAGE plpgsql
            AS $function$
                DECLARE version_gacha_id bigint;
                DECLARE prize_gacha_id bigint;
                DECLARE prize_gacha_rank_id bigint;
                DECLARE canonical_gacha_id bigint;
                BEGIN
                    IF NEW.gacha_rank_id IS NULL THEN
                        RETURN NEW;
                    END IF;
                    SELECT gacha_id INTO version_gacha_id
                    FROM catalog_gacha_versions
                    WHERE id = NEW.gacha_version_id;
                    SELECT gacha_id, gacha_rank_id INTO prize_gacha_id, prize_gacha_rank_id
                    FROM catalog_prizes
                    WHERE id = NEW.prize_id;
                    SELECT gacha_id INTO canonical_gacha_id
                    FROM catalog_gacha_ranks
                    WHERE id = NEW.gacha_rank_id;
                    IF version_gacha_id IS NULL
                       OR version_gacha_id IS DISTINCT FROM prize_gacha_id
                       OR version_gacha_id IS DISTINCT FROM canonical_gacha_id
                       OR (prize_gacha_rank_id IS DISTINCT FROM NEW.gacha_rank_id AND NOT EXISTS (
                            SELECT FROM catalog_gachas WHERE id=version_gacha_id AND gacha_type='game'
                       )) THEN
                        RAISE EXCEPTION 'Cross-Gacha canonical Version Prize relation is not allowed';
                    END IF;
                    RETURN NEW;
                END;
                $function$;

            CREATE OR REPLACE FUNCTION v2_catalog_guard_pinned_rank()
             RETURNS trigger
             LANGUAGE plpgsql
            AS $function$
                DECLARE kind text;
                BEGIN
                    SELECT gacha.gacha_type INTO STRICT kind FROM catalog_gacha_versions version
                    JOIN catalog_gachas gacha ON gacha.id = version.gacha_id WHERE version.id = NEW.gacha_version_id;
                    IF kind = 'game' THEN
                        IF NEW.game_rank IS NULL OR NEW.game_csv_row IS NULL OR NEW.initial_inventory <> 0
                          OR NEW.shipping_only OR NEW.exchange_only OR NEW.published_video_revision_id IS NOT NULL
                          OR NEW.presentation_asset_id IS NULL OR NOT EXISTS (
                            SELECT FROM catalog_gacha_ranks gr
                            JOIN catalog_rank_master_revisions rr ON rr.rank_master_id=gr.rank_master_id
                            JOIN catalog_gacha_versions v ON v.gacha_id=gr.gacha_id
                            WHERE gr.id=NEW.gacha_rank_id AND rr.id=NEW.published_rank_revision_id AND v.id=NEW.gacha_version_id
                            AND NEW.game_rank=CASE
                              WHEN NEW.exchange_points>=50::bigint*v.price_points THEN 1
                              WHEN NEW.exchange_points>=10::bigint*v.price_points THEN 2
                              WHEN NEW.exchange_points>=5::bigint*v.price_points THEN 3
                              WHEN NEW.exchange_points>=2::bigint*v.price_points THEN 4
                              WHEN NEW.exchange_points::numeric*5>=6::bigint*v.price_points THEN 5 ELSE 6 END
                          ) THEN RAISE EXCEPTION 'Invalid game prize'; END IF;
                    ELSIF NEW.game_rank IS NOT NULL OR NEW.game_csv_row IS NOT NULL THEN
                        RAISE EXCEPTION 'Game fields on conventional prize';
                    ELSIF kind = 'standard' THEN
                        IF NEW.published_rank_revision_id IS NOT NULL OR NEW.published_video_revision_id IS NOT NULL THEN
                            RAISE EXCEPTION 'Standard Gacha retains current Rank presentation';
                        END IF;
                    ELSE
                        IF (NEW.published_rank_revision_id IS NULL) <> (NEW.published_video_revision_id IS NULL)
                           OR (NEW.published_rank_revision_id IS NOT NULL AND NOT EXISTS (
                                SELECT 1 FROM catalog_gacha_ranks rank
                                JOIN catalog_rank_master_revisions revision ON revision.rank_master_id = rank.rank_master_id
                                JOIN catalog_gacha_rank_video_revisions video ON video.gacha_rank_id = rank.id
                                WHERE rank.id = NEW.gacha_rank_id AND revision.id = NEW.published_rank_revision_id
                                  AND video.id = NEW.published_video_revision_id
                           )) THEN
                            RAISE EXCEPTION 'Pinned presentation must belong to the Prize Canonical Rank';
                        END IF;
                    END IF;
                    RETURN NEW;
                END;
                $function$;

            ALTER TABLE draw_results DROP CONSTRAINT draw_result_values_check,
                ADD CONSTRAINT draw_result_values_check CHECK (
                    request_sequence>0 AND draw_sequence_number>0 AND consumed_points>=0 AND point_back_amount>=0
                    AND random_value BETWEEN 0 AND 999999999999 AND display_snapshot_sha256 ~ '^[0-9a-f]{64}$'
                    AND jsonb_typeof(display_snapshot)='object' AND (
                      (result_type='prize' AND gacha_version_prize_id IS NOT NULL AND point_back_amount=0 AND
                       ((rank_id IS NOT NULL AND rank_master_revision_id IS NULL AND gacha_rank_video_revision_id IS NULL)
                        OR (rank_id IS NULL AND rank_master_revision_id IS NOT NULL)))
                      OR (result_type='point_back' AND gacha_version_prize_id IS NULL AND rank_id IS NULL
                         AND rank_master_revision_id IS NULL AND gacha_rank_video_revision_id IS NULL AND point_back_amount>=0)
                    )
                );

            CREATE OR REPLACE FUNCTION v2_catalog_guard_canonical_draw_revision()
             RETURNS trigger
             LANGUAGE plpgsql
            AS $function$
                DECLARE canonical_gacha_rank_id bigint;
                DECLARE canonical_rank_master_id bigint;
                DECLARE revision_master_id bigint;
                DECLARE video_gacha_rank_id bigint;
                BEGIN
                    IF EXISTS (SELECT FROM draw_requests d JOIN catalog_gacha_versions v ON v.id=d.gacha_version_id
                               JOIN catalog_gachas g ON g.id=v.gacha_id WHERE d.id=NEW.draw_request_id AND g.gacha_type='game') THEN
                        IF NEW.rank_master_revision_id IS NULL OR NEW.gacha_rank_video_revision_id IS NOT NULL
                            OR NEW.gacha_rank_video_item_id IS NOT NULL OR NOT EXISTS (
                                SELECT FROM draw_requests d JOIN catalog_gacha_version_prizes p ON p.gacha_version_id=d.gacha_version_id
                                WHERE d.id=NEW.draw_request_id AND p.id=NEW.gacha_version_prize_id
                                AND p.published_rank_revision_id=NEW.rank_master_revision_id
                                AND NEW.gacha_draw_state_id=d.gacha_draw_state_id AND NEW.probability_version_id=d.probability_version_id
                            ) THEN RAISE EXCEPTION 'Game rank snapshot mismatch'; END IF;
                        RETURN NEW;
                    END IF;
                    IF NEW.rank_master_revision_id IS NOT NULL AND NEW.gacha_rank_video_revision_id IS NULL THEN
                        RAISE EXCEPTION 'Canonical draw requires video';
                    END IF;
                    IF NEW.rank_master_revision_id IS NULL THEN
                        RETURN NEW;
                    END IF;
                    SELECT prize.gacha_rank_id, gacha_rank.rank_master_id
                      INTO canonical_gacha_rank_id, canonical_rank_master_id
                    FROM catalog_gacha_version_prizes relation
                    JOIN catalog_prizes prize ON prize.id = relation.prize_id
                    JOIN catalog_gacha_ranks gacha_rank ON gacha_rank.id = prize.gacha_rank_id
                    WHERE relation.id = NEW.gacha_version_prize_id
                      AND relation.gacha_rank_id = prize.gacha_rank_id;
                    SELECT rank_master_id INTO revision_master_id
                    FROM catalog_rank_master_revisions
                    WHERE id = NEW.rank_master_revision_id;
                    SELECT gacha_rank_id INTO video_gacha_rank_id
                    FROM catalog_gacha_rank_video_revisions
                    WHERE id = NEW.gacha_rank_video_revision_id;
                    IF canonical_gacha_rank_id IS NULL
                       OR revision_master_id IS DISTINCT FROM canonical_rank_master_id
                       OR video_gacha_rank_id IS DISTINCT FROM canonical_gacha_rank_id THEN
                        RAISE EXCEPTION 'Canonical Draw presentation Revision ownership is invalid';
                    END IF;
                    RETURN NEW;
                END;
                $function$;

            SQL);
    }

    public function down(): void
    {
        throw new LogicException('Retain game releases and use a forward correction.');
    }
};
