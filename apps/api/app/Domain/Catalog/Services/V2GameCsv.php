<?php

namespace App\Domain\Catalog\Services;

use App\Domain\Catalog\Exceptions\V2CatalogException;
use App\Domain\ContentContact\Services\V2ContentContactAdminService;
use App\Domain\MemberRank\Services\V2MemberRankGachaCondition;
use App\Domain\Reporting\Services\V2CsvWriter;
use App\Models\V2\Admin;
use App\Support\V2ExternalId;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Str;

final class V2GameCsv
{
    public const DEFAULTS = [
        'audience_code' => 'all_users', 'first_time_eligible_days' => 7, 'member_rank_mode' => 'none', 'member_rank_level' => null,
        'purchase_count_mode' => 'none', 'purchase_count_value' => null, 'purchase_amount_mode' => 'none', 'purchase_amount_value' => null,
    ];

    private function conditions(object $tier): array
    {
        if ($tier->version_id) {
            return (array) DB::table('catalog_gacha_versions')->where('id', $tier->version_id)
                ->firstOrFail(array_keys(self::DEFAULTS));
        }

        return json_decode($tier->conditions, true) + self::DEFAULTS;
    }

    // A condition or card visibility change produces a fresh version. Do not reload
    // images, prices, probabilities or rank revisions from mutable library records.
    public function configure(object $parent, object $tier, array &$input, Admin $admin): void
    {
        $before = $this->conditions($tier);
        $conditions = array_key_exists('conditions', $input) ? $input['conditions'] : $before;
        if (! is_array($conditions) || count($conditions) !== count(self::DEFAULTS)
            || array_diff_key(self::DEFAULTS, $conditions)
            || ! in_array($conditions['audience_code'], ['all_users', 'first_time_users', 'line_users'], true)
            || ! is_int($conditions['first_time_eligible_days']) || $conditions['first_time_eligible_days'] < 1
            || $conditions['first_time_eligible_days'] > 365) {
            V2GameCatalog::invalid();
        }
        V2MemberRankGachaCondition::validate($conditions);
        V2GachaPurchaseCondition::validate($conditions);
        if (! $tier->version_id) {
            if (array_key_exists('hidden_ids', $input)) {
                V2GameCatalog::invalid();
            }
            $input['conditions'] = json_encode($conditions);

            return;
        }

        unset($input['conditions']);
        if (! array_key_exists('hidden_ids', $input) && $conditions == $before) {
            return;
        }
        $rows = V2PrizeDisplay::rows($tier->version_id)
            ->join('catalog_probability_entries as e', 'e.gacha_version_prize_id', '=', 'r.id')
            ->addSelect(['r.*', 'd.display_name as correction', 'e.rate_units'])->orderBy('e.sort_order')->get();
        $current = $rows->where('is_visible', false)->pluck('external_id')->all();
        $hidden = array_key_exists('hidden_ids', $input) ? $input['hidden_ids'] : $current;
        unset($input['hidden_ids']);
        if (! is_array($hidden) || ! array_is_list($hidden) || count($hidden) > 200
            || array_filter($hidden, fn ($id) => ! is_string($id))
            || array_diff($hidden, $rows->pluck('external_id')->all()) || count(array_unique($hidden)) !== count($hidden)) {
            V2GameCatalog::invalid();
        }
        if ($conditions == $before && ! array_diff($hidden, $current) && count($hidden) === count($current)) {
            return;
        }
        $set = DB::table('game_sets')->where('version_id', $tier->version_id)->firstOrFail();
        $masters = V2GameCatalog::masters(json_decode($set->rank_ids));
        foreach (json_decode($set->rank_revisions) as $i => $revision) {
            $masters[$i]->current_revision_id = $revision;
        }
        $source = clone $parent;
        $source->rank_ids = $set->rank_ids;
        $plan = ['return_percent' => $set->return_percent, 'rows' => []];
        $assets = $orders = $rates = [];
        foreach ($rows as $r) {
            $plan['rows'][] = ['row' => $r->game_csv_row, 'external_id' => $r->external_id, 'name' => $r->registered_name,
                'grade_label' => $r->grade_label, 'rank' => $r->game_rank, 'reference_stock' => $r->game_reference,
                'exchange_points' => $r->exchange_points, 'cost_price' => $r->cost_price];
            $assets[] = [$r->presentation_asset_id, $r->correction, $r->revision, null, ! in_array($r->external_id, $hidden, true)];
            $orders[] = $r->sort_order;
            $rates[] = ['units' => $r->rate_units, 'points' => $r->exchange_points];
        }
        $plan['plan_checksum'] = hash('sha256', json_encode([$tier->version_id, $conditions, $plan, $assets, $orders, $rates]));
        $this->save($source, $tier, $plan, $masters, $assets, $orders, $rates, $admin, $conditions);
    }

    public static function rank(int $points, int $price): int
    {
        return match (true) {
            $points >= 50 * $price => 1,
            $points >= 10 * $price => 2,
            $points >= 5 * $price => 3,
            $points >= 2 * $price => 4,
            5 * $points >= 6 * $price => 5,
            default => 6,
        };
    }

    private function number(string $text, int $minimum = 0): int
    {
        if (! ctype_digit($text) || (int) $text < $minimum || (int) $text > 2147483647) {
            throw new \InvalidArgumentException('交換ポイント・原価・表示順の整数範囲を確認してください。');
        }

        return (int) $text;
    }

    public function plan(object $parent, object $tier, array $input, ?Admin $admin): array
    {
        $input['expected_version_revision'] = $input['expected_revision'];
        unset($input['expected_revision']);
        $nameWarnings = $errors = $rows = $assets = $orders = $seen = $rates = [];
        $totals = array_fill(1, 6, [0, 0]);
        try {
            $csv = app(V2PrizeImportCsv::class)->parse($input, $admin !== null, game: true);
        } catch (V2CatalogException $e) {
            $error = $e->details['errors'][0];
            $errors[] = ($error['row'] ?? 1).'行目 '.$error['message'];
            $csv = ['rows' => [], 'sha256' => ''];
        }
        $library = app(V2ContentContactAdminService::class)->prizeLibraryEntries(
            array_column(array_column($csv['rows'], 'values'), '管理ID'), $admin !== null
        );
        $conflicts = V2GameRelease::cardConflicts(array_values(array_map(fn ($entry) => [
            'ext' => $entry['banner']->external_id, 'img' => $entry['asset']?->id,
        ], $library)), false);
        $old = $tier->version_id ? V2PrizeDisplay::rows($tier->version_id)->addSelect('r.is_visible')->get()->keyBy('external_id') : collect();
        foreach ($csv['rows'] as $record) {
            $values = $record['values'];
            $row = $record['row'];
            try {
                $id = V2ExternalId::normalize($values['管理ID'], new \InvalidArgumentException('管理IDが不正です。'));
                if (! $id && $id !== '0' || isset($seen[$id])) {
                    throw new \InvalidArgumentException('管理IDの空欄または重複です。');
                }
                $seen[$id] = true;
                $item = $library[$id] ?? null;
                $asset = $item['asset'] ?? null;
                if (! $asset || ! $item['version'] || $asset->archived_at || ! $asset->is_public || $asset->media_type !== 'image') {
                    throw new \InvalidArgumentException('画像ライブラリの登録と公開状態を確認してください。');
                }
                if (isset($conflicts[$id][$asset->id]) || ($item['banner']->shipping_only ?? false)) {
                    throw new \InvalidArgumentException("管理ID {$id} 発送のみ・交換専用の景品や画像は登録できません。");
                }
                if (isset($values['カード名']) && $values['カード名'] !== '' && $values['カード名'] !== $item['version']->title) {
                    $nameWarnings[] = "[CARD_NAME_MISMATCH] {$row}行目 {$id} カード名がライブラリのタイトルと異なります。";
                }
                $previous = $old->get($id);
                $grade = array_key_exists('グレード', $values)
                    ? V2PrizeDisplay::values(['grade_label' => $values['グレード']], false)['grade_label']
                    : $previous?->grade_label;
                $name = $previous?->registered_name ?? $item['version']->title;
                if (mb_strlen($name) > 191) {
                    throw new \InvalidArgumentException('景品名が長すぎます。');
                }
                $reference = $values['在庫参考値'] ?? '';
                if ($reference !== '' && (! ctype_digit($reference) || (int) $reference > 2147483647)) {
                    throw new \InvalidArgumentException('在庫参考値は空欄または0から2147483647の整数で指定してください。');
                }
                $points = $this->number($values['交換ポイント']);
                $cost = $this->number($values['原価']);
                $order = ($values['表示順'] ?? '') !== '' ? $this->number($values['表示順'], 1) : count($rows) + 1;
                $units = V2FixedPercentage::parse($values['確率']);
                $rank = self::rank($points, $tier->price_points);
                $rows[] = ['row' => $row, 'external_id' => $id, 'reference_stock' => $reference === '' ? null : (int) $reference, 'name' => $name, 'grade_label' => $grade,
                    'exchange_points' => $points, 'cost_price' => $cost, 'rank' => $rank, 'percentage' => V2FixedPercentage::format($units)];
                $assets[] = [$asset->id, $previous?->display_name, $previous?->revision, $item['version']->id, $previous?->is_visible ?? true];
                $orders[] = $order;
                $rates[] = ['units' => $units, 'points' => $points];
                $totals[$rank][0]++;
                $totals[$rank][1] += $units;
            } catch (V2CatalogException|\InvalidArgumentException $e) {
                $errors[] = $row.'行目 '.($e instanceof V2CatalogException && str_starts_with($e->getMessage(), 'Fixed')
                    ? '確率は0より大きく小数10桁以内にしてください。' : $e->getMessage());
            }
        }
        $units = array_sum(array_column($rates, 'units'));
        if ($units !== V2FixedPercentage::SCALE) {
            $errors[] = '確率の合計を100%にしてください。';
        }
        $breakdown = [];
        foreach ($totals as $rank => [$count, $sum]) {
            $breakdown[] = ['rank' => $rank, 'count' => $count, 'percentage' => self::percent($sum)];
        }
        $price = $tier->price_points;
        // Scale the integer numerator first. Round once, at the display boundary.
        $return = DB::selectOne(<<<'SQL'
            SELECT trim_scale(trunc(n/d, 20))::text AS raw,
                (div(n*200+d,2*d)/100)::numeric(24,2)::text AS shown
            FROM (SELECT coalesce(sum(units*points),0)::numeric(60,24) n, ?::numeric*10000000000 d
                FROM jsonb_to_recordset(?::jsonb) AS r(units numeric,points numeric)) x
            SQL, [$price, json_encode($rates)]);
        $warnings = [...$nameWarnings, ...V2GameRelease::mismatches($parent->id, $tier->gacha_id, $price, $rows)];
        $masters = V2GameCatalog::masters(json_decode($parent->rank_ids));
        $checksum = hash('sha256', json_encode([$parent->id, $parent->revision, $tier->gacha_id, $csv['sha256'],
            $rows, $assets, $masters, $warnings], JSON_THROW_ON_ERROR));
        $errorCsv = null;
        if ($errors) {
            $stream = fopen('php://temp', 'w+b');
            app(V2CsvWriter::class)->write($stream, ['理由'], array_map(fn ($e) => ['理由' => $e], $errors));
            rewind($stream);
            $errorCsv = base64_encode(stream_get_contents($stream));
            fclose($stream);
        }
        $plan = ['plan_checksum' => $checksum, 'rows' => $rows, 'totals' => $breakdown, 'percentage' => self::percent($units),
            'return_exact' => $return->raw, 'return_percent' => $return->shown, 'warnings' => $warnings,
            'errors' => $errors, 'error_csv_base64' => $errorCsv];
        if ($admin) {
            if ($errors) {
                throw new V2CatalogException('CSV_VALIDATION_FAILED', 422, 'CSVを確認してください。',
                    ['error_count' => count($errors), 'error_csv_base64' => $errorCsv]);
            }
            if (! hash_equals($checksum, $input['plan_checksum'])) {
                V2GameCatalog::conflict();
            }
            $this->save($parent, $tier, $plan, $masters, $assets, $orders, $rates, $admin, $this->conditions($tier));
        }

        return $plan;
    }

    private static function percent(int $units): string
    {
        return rtrim(rtrim(sprintf('%d.%010d', intdiv($units, 10000000000), $units % 10000000000), '0'), '.');
    }

    private function save(object $parent, object $tier, array $plan, array $masters, array $assets, array $orders, array $rates, Admin $admin, array $conditions): void
    {
        $price = $tier->price_points;
        $number = DB::table('catalog_gacha_versions')->where('gacha_id', $tier->gacha_id)->max('version_number') + 1;
        $vid = DB::table('catalog_gacha_versions')->insertGetId([
            'public_id' => Str::uuid7(), 'gacha_id' => $tier->gacha_id, 'version_number' => $number, 'status' => 'draft',
            'title' => $parent->title, 'price_points' => $price, 'total_count' => null, 'allowed_draw_counts' => '[1]',
            'daily_draw_limit' => 0, 'publish_start_at' => $parent->publish_start_at,
        ] + $conditions);
        $pid = DB::table('catalog_probability_versions')->insertGetId([
            'public_id' => Str::uuid7(), 'gacha_version_id' => $vid, 'version_number' => 1, 'status' => 'draft',
            'snapshot_sha256' => $plan['plan_checksum'],
        ]);
        $stage = DB::table('catalog_probability_stages')->insertGetId([
            'public_id' => Str::uuid7(), 'probability_version_id' => $pid, 'code' => '__game_fixed_v1',
            'display_name' => 'Game', 'condition_type' => 'sold_count', 'min_draw_number' => 1, 'sort_order' => 1,
        ]);
        $ranks = [];
        foreach ($masters as $i => $master) {
            $key = ['gacha_id' => $tier->gacha_id, 'rank_master_id' => $master->id];
            $ranks[$i + 1] = DB::table('catalog_gacha_ranks')->where($key)->value('id')
                ?? DB::table('catalog_gacha_ranks')->insertGetId($key + ['public_id' => Str::uuid7()]);
        }
        // A tier keeps one catalog identity per external ID. Rank and economics belong to the version.
        $identities = DB::table('catalog_prizes')->where('gacha_id', $tier->gacha_id)
            ->whereIn('external_id', array_column($plan['rows'], 'external_id'))->pluck('id', 'external_id');
        foreach ($plan['rows'] as $i => $item) {
            $rank = $item['rank'];
            $content = ['gacha_rank_id' => $ranks[$rank], 'presentation_asset_id' => $assets[$i][0],
                'display_name' => $item['name'], 'display_price' => 0, 'exchange_points' => $item['exchange_points'],
                'shipping_only' => false, 'exchange_only' => false, 'cost_price' => $item['cost_price'], 'is_visible' => $assets[$i][4]];
            $id = (string) Str::uuid7();
            $prize = $identities->get($item['external_id']) ?? DB::table('catalog_prizes')->insertGetId($content + ['public_id' => $id, 'external_id' => $item['external_id'],
                'code' => 'prize-'.str_replace('-', '', $id), 'gacha_id' => $tier->gacha_id]);
            $rid = DB::table('catalog_gacha_version_prizes')->insertGetId($content + [
                'gacha_version_id' => $vid, 'prize_id' => $prize, 'initial_inventory' => 0, 'sort_order' => $orders[$i],
                'game_reference' => $item['reference_stock'], 'game_rank' => $rank, 'game_csv_row' => $item['row'], 'published_rank_revision_id' => $masters[$rank - 1]->current_revision_id,
            ]);
            if ($item['grade_label'] !== null || $assets[$i][1] !== null) {
                DB::table('catalog_gacha_version_prize_display')->insert(['gacha_version_prize_id' => $rid,
                    'grade_label' => $item['grade_label'], 'display_name' => $assets[$i][1], 'revision' => 1,
                    'updated_by_admin_id' => $admin->id, 'updated_at' => DB::raw('clock_timestamp()')]);
            }
            DB::table('catalog_probability_entries')->insert(['probability_stage_id' => $stage, 'result_type' => 'prize',
                'gacha_version_prize_id' => $rid, 'probability_ppm' => null, 'rate_units' => $rates[$i]['units'], 'sort_order' => $i + 1]);
        }
        DB::table('game_sets')->insert(['version_id' => $vid, 'probability_id' => $pid, 'rank_ids' => $parent->rank_ids,
            'rank_revisions' => json_encode(array_column($masters, 'current_revision_id')), 'prize_count' => count($rates),
            'return_percent' => $plan['return_percent'], 'ranks' => json_encode([50*$price, 10*$price, 5*$price,
                2*$price, intdiv(6*$price+4, 5), min(array_column($rates, 'points'))])]);
        DB::table('game_candidates')->where('gacha_id', $tier->gacha_id)->update(['version_id' => $vid]);
    }
}
