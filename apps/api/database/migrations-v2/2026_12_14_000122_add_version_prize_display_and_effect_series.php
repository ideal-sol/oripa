<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Support\Facades\DB;

return new class extends Migration
{
    public function up(): void
    {
        DB::statement("ALTER TABLE catalog_gacha_versions ADD COLUMN effect_series text CHECK (effect_series IN ('pokezou', 'iseki', 'battle', 'orika'))");
        DB::statement(<<<'SQL'
            CREATE TABLE catalog_gacha_version_prize_display (
                gacha_version_prize_id bigint PRIMARY KEY REFERENCES catalog_gacha_version_prizes(id) ON DELETE CASCADE,
                grade_label varchar(16),
                display_name varchar(191),
                revision integer NOT NULL CHECK (revision > 0),
                updated_by_admin_id bigint REFERENCES admins(id),
                updated_at timestamptz NOT NULL
            )
            SQL);
        DB::statement(<<<'SQL'
            CREATE TABLE catalog_prize_display_history (
                id bigserial PRIMARY KEY,
                gacha_public_id uuid NOT NULL,
                version_public_id uuid NOT NULL,
                prize_public_id uuid NOT NULL,
                admin_id bigint NOT NULL REFERENCES admins(id),
                revision integer NOT NULL,
                before_values jsonb NOT NULL,
                after_values jsonb NOT NULL,
                occurred_at timestamptz NOT NULL
            )
            SQL);
    }

    public function down(): void
    {
        throw new LogicException('Retain version prize display history and use a forward correction.');
    }
};
