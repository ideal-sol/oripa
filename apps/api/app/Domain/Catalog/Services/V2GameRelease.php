<?php

namespace App\Domain\Catalog\Services;

use Carbon\CarbonImmutable;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Str;

final class V2GameRelease
{
    public function pending(string $id, bool $lock = false): ?object
    {
        return DB::table('game_schedules')->where('parent_id', $id)->whereIn('status', ['scheduled', 'processing'])
            ->when($lock, fn ($q) => $q->lockForUpdate())->first();
    }

    public function build(string $id): void
    {
        if (! DB::table('game_builds')->where('id', $id)->lockForUpdate()->first()?->enabled) {
            V2GameCatalog::conflict('使用できるゲーム版を指定してください。');
        }
    }

    public function within(object $parent, string $time): bool
    {
        $at = CarbonImmutable::parse($time);

        return $at->gte($parent->publish_start_at) && (! $parent->publish_end_at || $at->lt($parent->publish_end_at));
    }

    public static function mismatches(string $parent, ?int $except = null, ?int $price = null, array $rows = []): array
    {
        $seen = $stocks = $warnings = [];
        $check = function ($price, $row, $id, $points, $stock) use (&$seen, &$stocks, &$warnings) {
            $place = "{$price}コイン {$row}行目";
            if (isset($seen[$id]) && $points !== $seen[$id][1]) {
                [$other, $amount] = $seen[$id];
                $warnings[] = "{$id} の交換ポイントが異なります。{$other} は {$amount}、{$place} は {$points}";
            }
            if ($stock !== null) {
                if (isset($stocks[$id]) && $stock !== $stocks[$id][1]) {
                    [$other, $amount] = $stocks[$id];
                    $warnings[] = "{$id} の在庫参考値が異なります。{$other} は {$amount}、{$place} は {$stock}";
                }
                $stocks[$id] ??= [$place, $stock];
            }
            $seen[$id] ??= [$place, $points];
        };
        $existing = DB::table('game_candidates as c')
            ->join('catalog_gacha_version_prizes as r', 'r.gacha_version_id', '=', 'c.version_id')
            ->join('catalog_prizes as p', 'p.id', '=', 'r.prize_id')->where('c.parent_id', $parent)
            ->when($except, fn ($q) => $q->where('c.gacha_id', '<>', $except))->orderBy('c.gacha_id')->orderBy('r.id')
            ->get(['c.price_points', 'r.game_csv_row', 'p.external_id', 'r.exchange_points', 'r.game_reference']);
        foreach ($existing as $row) {
            $check($row->price_points, $row->game_csv_row, $row->external_id, $row->exchange_points, $row->game_reference);
        }
        foreach ($rows as $row) {
            $check($price, $row['row'], $row['external_id'], $row['exchange_points'], $row['reference_stock']);
        }

        return $warnings;
    }

    /** The CSV, preflight, commit and worker use the same ID + image predicate. */
    public static function cardConflicts(array $cards, bool $lock): array
    {
        $conflicts = [];
        foreach (DB::select('SELECT * FROM game_card_conflicts(?,?)', [json_encode($cards, JSON_THROW_ON_ERROR), $lock]) as $row) {
            $conflicts[$row->external_key][$row->image] = true;
        }

        return $conflicts;
    }

    // Lock after the parent, schedule, build and ordered tiers. CSV import also takes
    // banners before assets and ranks. Re-read status after waiting for other writers.
    public function referenceIssues(object $parent, iterable $tiers, bool $lock, ?object $release = null): array
    {
        $issues = [];
        $versions = collect($tiers)->pluck('version_id')->filter();
        $prizes = DB::table('catalog_gacha_version_prizes as vp')
            ->join('catalog_gacha_versions as v', 'v.id', '=', 'vp.gacha_version_id')
            ->join('catalog_prizes as p', 'p.id', '=', 'vp.prize_id')
            ->join('catalog_gacha_ranks as gr', 'gr.id', '=', 'vp.gacha_rank_id')
            ->whereIn('v.id', $versions)->orderBy('vp.id')
            ->get(['vp.id', 'v.price_points', 'p.external_id', 'vp.presentation_asset_id', 'vp.game_rank', 'vp.published_rank_revision_id', 'gr.rank_master_id']);
        $images = $prizes->pluck('presentation_asset_id')->unique();
        $read = fn ($query) => $query->orderBy('id')->when($lock, fn ($q) => $q->sharedLock())->get();
        $read(DB::table('content_banners')->select('id')->whereIn('external_id', $prizes->pluck('external_id')->unique()));
        $assets = $read(DB::table('catalog_presentation_assets')->select('id', 'public_id', 'media_type', 'is_public', 'archived_at')
            ->where('public_id', $parent->presentation_asset_id)->orWhereIn('id', $images))
            ->filter(fn ($a) => $a->media_type === 'image' && $a->is_public && ! $a->archived_at);
        if (! $assets->contains('public_id', $parent->presentation_asset_id)) {
            $issues['invalid_thumbnail'] = 'サムネイルに公開中の画像を指定してください。';
        }
        if ($parent->category_id && ! $read(DB::table('catalog_categories')->where('public_id', $parent->category_id))
            ->whereNull('archived_at')->where('is_visible', true)->count()) {
            $issues['invalid_category'] = '表示できるカテゴリを指定してください。';
        }
        $tags = DB::table('game_tags')->where('parent_id', $parent->id)->pluck('tag_id');
        if ($read(DB::table('catalog_tags')->whereIn('public_id', $tags))
            ->whereNull('archived_at')->where('is_visible', true)->count() !== $tags->count()) {
            $issues['invalid_tags'] = '表示できるタグを指定してください。';
        }
        // Scheduled and build-only actions must use the frozen mapping even if the draft has moved on.
        $ids = ($release ?? $parent)->rank_ids;
        $revisions = $release->rank_revisions ?? (collect($tiers)->first()->rank_revisions ?? null);
        $ranks = $read(DB::table('catalog_rank_masters')->whereIn('public_id', json_decode($ids)))
            ->keyBy('public_id');
        if (! DB::scalar('SELECT game_rank_mapping_valid(?,?)', [$ids, $revisions])) {
            $issues['invalid_rank'] = '有効なランクを6つ指定してください。';
        }
        foreach ($tiers as $tier) {
            if ($tier->version_id && ($tier->rank_ids !== $ids || $tier->rank_revisions !== $revisions)) {
                $issues['invalid_rank'] = $tier->price_points.'コインの等級対応をそろえてください。';
            }
        }
        $slots = json_decode($ids);
        $snapshots = json_decode($revisions ?? '[]');
        $excluded = self::cardConflicts($prizes->map(fn ($p) => [
            'ext' => $p->external_id, 'img' => $p->presentation_asset_id,
        ])->all(), $lock);
        $assets = $assets->keyBy('id');
        foreach ($prizes as $prize) {
            $key = $prize->external_id;
            $slot = $prize->game_rank - 1;
            if ($ranks->get($slots[$slot] ?? null)?->id !== $prize->rank_master_id
                || ($snapshots[$slot] ?? null) !== $prize->published_rank_revision_id) {
                $issues['invalid_rank'] = $prize->price_points.'コインの等級と改訂を確認してください。';
            }
            if (isset($excluded[$key][$prize->presentation_asset_id]) || ! $assets->has($prize->presentation_asset_id)) {
                $issues['invalid_prize_'.$prize->id] = "{$prize->price_points}コイン 管理ID {$key} の画像と交換専用区分を確認してください。";
            }
        }

        return $issues;
    }

    public function issues(object $parent, bool $lock = false): array
    {
        $issues = [];
        if ($parent->source_id !== $parent->current_id) {
            $issues[] = '作成元と現在の公開改訂が異なります。履歴を比較し、候補を作り直してください。';
        }
        if (! $parent->build_id) {
            $issues[] = '使用できるゲーム版を指定してください。';
        } elseif (! $lock && ($issue = V2GameLifecycle::issue($parent, $parent->build_id, $parent->recovery_id, false))) {
            // act() already checked the execution path under lock before locking the tiers.
            $issues[] = $issue;
        }
        $tiers = DB::table('game_candidates as t')->leftJoin('game_sets as s', 't.version_id', '=', 's.version_id')
            ->where('t.parent_id', $parent->id)->orderBy('t.gacha_id')->get();
        if ($tiers->count() < 1 || $tiers->count() > 20) {
            $issues[] = '公開する段は1〜20段です。';
        }
        if ($tiers->duplicates('price_points')->isNotEmpty()) {
            $issues[] = '消費コインの重複を解消してください。';
        }
        foreach ($tiers as $t) {
            if (! $t->version_id) {
                $issues[] = $t->price_points.'コインの景品が未登録です。';
                continue;
            }
            $check = DB::selectOne(<<<'SQL'
                SELECT count(*) n, count(distinct r.id) prizes, sum(e.rate_units) units,
                    bool_and(e.rate_units > 0 AND e.result_type='prize' AND r.game_rank IS NOT NULL
                        AND a.is_public AND a.archived_at IS NULL AND a.media_type='image') valid
                FROM catalog_probability_stages s JOIN catalog_probability_entries e ON e.probability_stage_id=s.id
                JOIN catalog_gacha_version_prizes r ON r.id=e.gacha_version_prize_id
                JOIN catalog_presentation_assets a ON a.id=r.presentation_asset_id
                WHERE s.probability_version_id=? AND r.gacha_version_id=? AND s.code='__game_fixed_v1'
                SQL, [$t->probability_id, $t->version_id]);
            if ($check->n !== $t->prize_count || $check->prizes !== $check->n || ! $check->valid
                || (int) $check->units !== V2FixedPercentage::SCALE) {
                $issues[] = $t->price_points.'コインの景品・画像・確率を確認してください。';
            }
        }

        return [...$issues, ...array_values($this->referenceIssues($parent, $tiers, $lock)), ...self::mismatches($parent->id)];
    }

    private function reset(object $p): void
    {
        $r = DB::table('game_releases')->where('id', $p->current_id)->first();
        DB::table('game_candidates')->where('parent_id', $p->id)->delete();
        if ($r) {
            $columns = ['parent_id', 'gacha_id', 'version_id', 'price_points', 'sort_order', 'available', 'show_lineup'];
            DB::table('game_candidates')->insertUsing($columns,
                DB::table('game_details')->where('release_id', $r->id)->select($columns));
        }
        DB::table('game_parents')->where('id', $p->id)->update(['source_id' => $p->current_id,
            'build_id' => $r->build_id ?? $p->build_id, 'rank_ids' => $r->rank_ids ?? $p->rank_ids]);
    }

    public function act(object $p, string $action, array $input, string $actor): string
    {
        $schedule = $this->pending($p->id, true);
        $parent = DB::table('game_parents')->where('id', $p->id);
        if ($action === 'reset') {
            $this->reset($p);

            return $p->current_id ?? '';
        }
        if ($action === 'pause' || $action === 'resume') {
            if (! $p->current_id || $p->paused === ($action === 'pause')) {
                V2GameCatalog::conflict();
            }
            $parent->update(['paused' => $action === 'pause']);

            return $p->current_id;
        }
        if ($action === 'end' || $action === 'cancel') {
            if ($action === 'cancel' && $schedule?->status !== 'scheduled') {
                V2GameCatalog::conflict('処理中または取消できない予約です。');
            }
            if ($schedule) {
                $this->finish($schedule, 'cancelled', $action);
            }
            if ($action === 'end') {
                $parent->update(['ended' => true]);
            }

            return $schedule->release_id ?? $p->current_id ?? '';
        }
        if (! in_array($action, ['publish', 'schedule', 'switch'], true)) {
            V2GameCatalog::invalid();
        }
        if ($schedule) {
            V2GameCatalog::conflict('先に予約を取り消してください。');
        }
        $switch = $action === 'switch';
        $build = $switch ? $input['build_id'] : $p->build_id;
        if (! $build || ($switch && ! $p->current_id)) {
            V2GameCatalog::conflict();
        }
        if ($issue = V2GameLifecycle::issue($p, $build, $p->recovery_id, true)) {
            V2GameCatalog::conflict($issue);
        }
        $tiers = $this->lockTiers($p->id, $switch ? $p->current_id : null);
        $issues = $switch
            ? $this->referenceIssues($p, $tiers, true, DB::table('game_releases')->where('id', $p->current_id)->firstOrFail())
            : $this->issues($p, true);
        if ($issues) {
            V2GameCatalog::conflict(reset($issues));
        }
        $at = $input['scheduled_at'] ?? null;
        $now = DB::scalar('select clock_timestamp()');
        if (($at && CarbonImmutable::parse($at)->lte($now)) || ! $this->within($p, $at ?? $now)) {
            V2GameCatalog::conflict('公開期間内の日時を指定してください。予約は未来の日時に限ります。');
        }
        $id = (string) Str::uuid7();
        $plan = $switch ? null : V2GameReferences::freeze($p->id, $input['references'] ?? []);
        DB::table('game_releases')->insert(['id' => $id, 'parent_id' => $p->id, 'build_id' => $build,
            'rank_ids' => $tiers[0]->rank_ids, 'rank_revisions' => $tiers[0]->rank_revisions, 'tier_count' => count($tiers),
            'reference_plan' => $plan, 'reference_actor' => $switch ? null : $actor]);
        foreach ($tiers as $tier) {
            if ($tier->status === 'draft') {
                DB::table('catalog_probability_versions')->where('id', $tier->probability_id)
                    ->update(['status' => 'published', 'revision' => DB::raw('revision+1')]);
                DB::table('catalog_gacha_versions')->where('id', $tier->version_id)->update(['status' => 'published',
                    'published_probability_version_id' => $tier->probability_id, 'revision' => DB::raw('revision+1')]);
            }
            DB::table('game_details')->insert(['id' => Str::uuid7(), 'parent_id' => $p->id, 'release_id' => $id,
                'gacha_id' => $tier->gacha_id, 'version_id' => $tier->version_id, 'probability_id' => $tier->probability_id,
                'price_points' => $tier->price_points, 'sort_order' => $tier->sort_order, 'available' => $tier->available, 'show_lineup' => $tier->show_lineup]);
        }
        if ($at) {
            DB::table('game_schedules')->insert(['id' => Str::uuid7(), 'parent_id' => $p->id, 'release_id' => $id,
                'expected_id' => $p->current_id, 'scheduled_at' => $at, 'status' => 'scheduled']);
        } else {
            $this->activate($p, $id, ! $switch);
            if (! $this->within($p, DB::scalar('SELECT clock_timestamp()'))) {
                V2GameCatalog::conflict('公開期間が終了しました。');
            }
        }

        return $id.' '.$build.' '.($at ?? '').($plan ? ' '.$plan : '');
    }

    // Parent and schedule precede build, then old and new tiers in one stable order.
    public function lockTiers(string $parent, ?string $release): array
    {
        DB::table('catalog_gachas')->where('game_parent_id', $parent)->orderBy('id')->lockForUpdate()->get(['id']);

        return DB::table($release ? 'game_details as t' : 'game_candidates as t')
            ->where($release ? 't.release_id' : 't.parent_id', $release ?? $parent)
            ->join('game_sets as s', 's.version_id', '=', 't.version_id')
            ->join('catalog_gacha_versions as v', 'v.id', '=', 's.version_id')
            ->join('catalog_probability_versions as b', 'b.id', '=', 's.probability_id')
            ->orderBy('t.gacha_id')->lock('FOR UPDATE OF v,b')->get(['t.*', 's.probability_id', 's.rank_ids', 's.rank_revisions', 'v.status'])->all();
    }

    public function activate(object $parent, string $release, bool $advance = false): void
    {
        $details = DB::table('game_details')->where('release_id', $release)->orderBy('gacha_id')->get();
        $open = DB::table('gacha_draw_states')->whereIn('gacha_id',
            DB::table('catalog_gachas')->where('game_parent_id', $parent->id)->select('id'))
            ->whereIn('status', ['selling', 'paused'])->lockForUpdate()->pluck('gacha_version_id');
        DB::table('gacha_draw_states')->whereIn('gacha_version_id', $open->diff($details->pluck('version_id')))
            ->update(['status' => 'closed', 'closed_at' => DB::raw('clock_timestamp()'), 'close_reason' => 'superseded']);
        foreach ($details as $t) {
            if (! $open->contains($t->version_id)) {
                DB::table('gacha_draw_states')->insert(['gacha_id' => $t->gacha_id, 'gacha_version_id' => $t->version_id,
                    'probability_version_id' => $t->probability_id, 'total_count' => null, 'started_at' => DB::raw('clock_timestamp()'),
                    'status' => 'selling']);
            }
        }
        DB::table('game_parents')->where('id', $parent->id)->update(['current_id' => $release]
            + ($advance ? ['source_id' => $release] : []));
        V2GameReferences::apply($parent->id, $release);
        V2GameProbe::recordStaleTargets($parent->id, $release);
    }

    public function finish(object $schedule, string $status, ?string $reason): void
    {
        DB::table('game_schedules')->where('id', $schedule->id)->update([
            'status' => $status, 'reason' => $reason, 'claim_token' => null, 'lease_expires_at' => null,
        ]);
    }
}
