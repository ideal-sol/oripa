<?php

namespace App\Domain\Catalog\Services;

use App\Domain\Catalog\Exceptions\V2CatalogException;
use Illuminate\Support\Facades\DB;
use Normalizer;

final class V2PrizeDisplay
{
    public static function values(array $input, bool $exchangeOnly): array
    {
        if ($input === [] || array_diff(array_keys($input), ['grade_label', 'display_name']) !== []) {
            throw new V2CatalogException('CATALOG_MUTATION_INVALID', 422, 'グレードまたは表示名を指定してください。');
        }
        foreach ($input as $key => $value) {
            if ($value === null) {
                continue;
            }
            if (! is_string($value) || str_contains($value, "\0")) {
                throw new V2CatalogException('CATALOG_MUTATION_INVALID', 422, '表示用訂正の値が不正です。');
            }
            $grade = $key === 'grade_label';
            $text = $grade ? Normalizer::normalize($value, Normalizer::FORM_KC) : $value;
            $text = is_string($text) ? preg_replace('/^\s+|\s+$/u', '', $text) : null;
            if ($text === null || mb_strlen($text) > ($grade ? 16 : 191)) {
                throw new V2CatalogException('CATALOG_MUTATION_INVALID', 422, $grade ? 'グレードは16文字までです。' : '表示名は191文字までです。');
            }
            if ($grade && $exchangeOnly && $text !== '') {
                throw new V2CatalogException('CATALOG_MUTATION_INVALID', 422, '交換専用の景品にグレードを設定できません。');
            }
            $input[$key] = $text === '' ? null : $text;
        }

        return $input;
    }

    public static function rows(int $versionId)
    {
        return DB::table('catalog_gacha_version_prizes as r')
            ->join('catalog_prizes as p', 'p.id', '=', 'r.prize_id')
            ->leftJoin('catalog_gacha_version_prize_display as d', 'd.gacha_version_prize_id', '=', 'r.id')
            ->where('r.gacha_version_id', $versionId)
            ->select(['r.id', 'r.display_name as registered_name', 'r.exchange_only', 'p.public_id', 'p.external_id',
                'd.display_name', 'd.grade_label', 'd.revision', 'd.updated_by_admin_id', 'd.updated_at']);
    }

    // Callers serialize all edits on the parent version in the same transaction.
    public static function save(object $row, array $patch, object $admin, object $gacha, object $version): array
    {
        $before = ['grade_label' => $row->grade_label, 'display_name' => $row->display_name];
        $after = array_replace($before, self::values($patch, (bool) $row->exchange_only));
        $revision = (int) $row->revision;
        if ($before !== $after) {
            $revision++;
            $now = now();
            DB::table('catalog_gacha_version_prize_display')->updateOrInsert(['gacha_version_prize_id' => $row->id],
                [...$after, 'revision' => $revision, 'updated_by_admin_id' => $admin->id, 'updated_at' => $now]);
            DB::table('catalog_prize_display_history')->insert([
                'gacha_public_id' => $gacha->public_id, 'version_public_id' => $version->public_id,
                'prize_public_id' => $row->public_id, 'admin_id' => $admin->id, 'revision' => $revision,
                'before_values' => json_encode([...$before, 'effective_name' => $before['display_name'] ?? $row->registered_name], JSON_THROW_ON_ERROR), 'after_values' => json_encode([...$after, 'effective_name' => $after['display_name'] ?? $row->registered_name], JSON_THROW_ON_ERROR),
                'occurred_at' => $now,
            ]);
        }

        return ['id' => $row->public_id, ...$after, 'revision' => $revision];
    }

    public static function inherit(object $source, int $targetId, bool $exchangeOnly, bool $sameVersion): void
    {
        if ($source->revision === null) {
            return;
        }
        DB::table('catalog_gacha_version_prize_display')->insert([
            'gacha_version_prize_id' => $targetId, 'grade_label' => $exchangeOnly ? null : $source->grade_label,
            'display_name' => $source->display_name, 'revision' => $sameVersion ? $source->revision : 1,
            'updated_by_admin_id' => $source->updated_by_admin_id, 'updated_at' => $source->updated_at,
        ]);
    }
}
