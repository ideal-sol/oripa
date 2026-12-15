<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Support\Facades\DB;

return new class extends Migration
{
    public function up(): void
    {
        DB::statement("ALTER TABLE catalog_gachas ADD COLUMN current_effect_series text CHECK (current_effect_series IN ('pokezou', 'iseki', 'battle', 'orika'))");

        // Unpublished rows can have lost their pointer. Only consider published snapshots.
        DB::statement(<<<'SQL'
            UPDATE catalog_gachas AS g
            SET current_effect_series = v.effect_series,
                revision = g.revision + 1,
                updated_at = CURRENT_TIMESTAMP
            FROM catalog_gacha_versions AS v
            WHERE g.gacha_type = 'standard'
              AND v.gacha_id = g.id AND v.status = 'published' AND v.effect_series IS NOT NULL
              AND (v.id = g.published_version_id OR (
                  g.published_version_id IS NULL AND g.first_published_at IS NOT NULL
                  AND v.id = (
                      SELECT history.id FROM catalog_gacha_versions AS history
                      WHERE history.gacha_id = g.id AND history.status = 'published'
                      ORDER BY history.version_number DESC LIMIT 1
                  )
              ))
            SQL);

        // Also covers publication by the previous runtime during rollout. Ordinary edits,
        // including explicit clears, must never reload the immutable snapshot.
        DB::unprepared(<<<'SQL'
            CREATE OR REPLACE FUNCTION catalog_set_current_effect_series() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                IF NEW.gacha_type = 'standard' AND NEW.published_version_id IS NOT NULL
                   AND NEW.published_version_id IS DISTINCT FROM OLD.published_version_id THEN
                    SELECT v.effect_series INTO STRICT NEW.current_effect_series
                    FROM catalog_gacha_versions AS v
                    WHERE v.id = NEW.published_version_id AND v.gacha_id = NEW.id;
                END IF;
                RETURN NEW;
            END;
            $$;

            CREATE TRIGGER catalog_set_current_effect_series
            BEFORE UPDATE OF published_version_id ON catalog_gachas
            FOR EACH ROW EXECUTE FUNCTION catalog_set_current_effect_series();
            SQL);
    }

    public function down(): void
    {
        throw new LogicException('Retain the current Gacha effect series and use a forward correction.');
    }
};
