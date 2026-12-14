<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Support\Facades\DB;

return new class extends Migration
{
    public function up(): void
    {
        DB::statement("ALTER TABLE catalog_gacha_versions ADD COLUMN effect_series text CHECK (effect_series IN ('pokezou', 'iseki', 'battle', 'orika'))");
        DB::statement('ALTER TABLE content_banners ADD COLUMN grade_label varchar(16)');
        DB::statement('ALTER TABLE content_banner_import_rows ADD COLUMN grade_label varchar(16), ADD COLUMN grade_label_provided boolean NOT NULL DEFAULT false');
        DB::statement('ALTER TABLE catalog_prizes ADD COLUMN source_banner_id bigint REFERENCES content_banners(id)');

        $this->linkRecordedImports();
    }

    public function linkRecordedImports(): void
    {
        // A CSV creation used the exact library image. Require its original import audit,
        // unchanged prize and a unique historical owner of that image, including archives.
        DB::statement(<<<'SQL'
            WITH image_owner AS (
                SELECT link.presentation_asset_id AS asset_id, min(version.banner_id) AS banner_id,
                       min(version.created_at) AS first_used
                FROM content_version_assets link
                JOIN content_versions version ON version.id = link.content_version_id
                WHERE link.usage_type = 'image' AND version.banner_id IS NOT NULL
                GROUP BY link.presentation_asset_id HAVING count(DISTINCT version.banner_id) = 1
            )
            UPDATE catalog_prizes prize SET source_banner_id = owner.banner_id, revision = prize.revision + 1
            FROM image_owner owner JOIN content_banners banner ON banner.id = owner.banner_id
            WHERE prize.presentation_asset_id = owner.asset_id AND owner.first_used <= prize.created_at
              AND prize.source_banner_id IS NULL AND prize.archived_at IS NULL
              AND prize.revision = 1 AND prize.external_id IS NOT NULL
              AND EXISTS (
                SELECT 1 FROM audit_logs assigned
                JOIN audit_logs imported ON imported.request_id = assigned.request_id
                  AND imported.actor_public_id = assigned.actor_public_id
                JOIN catalog_gacha_versions gv ON gv.public_id = imported.target_public_id
                JOIN catalog_gacha_version_prizes relation ON relation.gacha_version_id = gv.id
                WHERE assigned.action_code = 'catalog.prize.external_id_changed'
                  AND assigned.target_public_id = prize.public_id
                  AND assigned.after_redacted->>'external_id' = prize.external_id
                  AND assigned.before_redacted->>'external_id' IS NULL
                  AND imported.action_code = 'catalog.gacha.prizes.imported' AND imported.outcome = 'success'
                  AND relation.prize_id = prize.id AND relation.presentation_asset_id = owner.asset_id
                  AND assigned.id < imported.id AND (imported.metadata_redacted->>'create_count')::integer > 0
                  AND prize.created_at = relation.created_at
                  AND (SELECT previous.after_redacted->>'external_id' FROM audit_logs previous
                       WHERE previous.target_type = 'banner' AND previous.target_public_id = banner.public_id
                         AND previous.action_code IN ('content.banner_created', 'content.banner_updated')
                         AND previous.outcome = 'success' AND previous.id < assigned.id
                       ORDER BY previous.id DESC LIMIT 1) = prize.external_id
                  AND assigned.occurred_at >= prize.created_at
                  AND date_trunc('second', assigned.occurred_at) = date_trunc('second', prize.created_at)
              )
            SQL);
    }

    public function down(): void
    {
        throw new LogicException('Retain prize registration identity and use a forward correction.');
    }
};
