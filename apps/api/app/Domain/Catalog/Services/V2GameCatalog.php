<?php

namespace App\Domain\Catalog\Services;

use App\Domain\Catalog\Exceptions\V2CatalogException;
use App\Models\V2\Admin;
use Carbon\CarbonImmutable;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Validator;
use Illuminate\Support\Str;

final class V2GameCatalog
{
    public function __construct(private V2GameRelease $release, private V2GameCsv $csv) {}

    public static function isTier(mixed $id): bool
    {
        return is_string($id) && DB::table('catalog_gachas')->where('gacha_type', 'game')
            ->where(Str::isUuid($id) ? 'public_id' : 'public_code', $id)->exists();
    }

    public static function conflict(string $message = '最新の状態を取得し直してください。'): never
    {
        throw new V2CatalogException('GAME_CONFLICT', 409, $message);
    }

    public static function invalid(string $message = '入力項目を確認してください。'): never
    {
        throw new V2CatalogException('GAME_INVALID', 422, $message);
    }

    private static function missing(): never
    {
        throw new V2CatalogException('GAME_NOT_FOUND', 404, '対象が見つかりません。');
    }

    public static function event(?string $parent, ?string $actor, string $action, string $detail): void
    {
        DB::table('game_events')->insert(['parent_id' => $parent, 'actor' => $actor, 'action' => $action, 'detail' => $detail]);
    }

    private function events(?string $parent): array
    {
        return DB::table('game_events')->where('parent_id', $parent)->orderByDesc('id')
            ->get(['actor', 'action', 'detail', 'created_at'])->map(function ($row) {
                $row->created_at = CarbonImmutable::parse($row->created_at)->toISOString();

                return $row;
            })->all();
    }

    private function summary(object $parent, ?object $schedules = null): array
    {
        $schedule = $schedules ? $schedules->get($parent->id) : $this->release->pending($parent->id);
        $state = $parent->ended ? 'ended' : ($parent->current_id ? ($parent->paused ? 'paused' : 'live')
            : ($schedule ? 'scheduled' : 'draft'));

        return ['id' => $parent->id, 'title' => $parent->title, 'state' => $state, 'revision' => $parent->revision,
            'current_id' => $parent->current_id, 'next_id' => $schedule?->release_id,
            'scheduled_at' => $schedule ? CarbonImmutable::parse($schedule->scheduled_at)->toISOString() : null,
            'processing' => $schedule?->status === 'processing'];
    }

    private function tiers(string $id, bool $published, array $returns = []): array
    {
        return DB::table($published ? 'game_details as t' : 'game_candidates as t')
            ->where($published ? 't.release_id' : 't.parent_id', $id)
            ->join('catalog_gachas as g', 'g.id', '=', 't.gacha_id')
            ->leftJoin('game_sets as s', 's.version_id', '=', 't.version_id')
            ->leftJoin('catalog_gacha_versions as v', 'v.id', '=', 't.version_id')
            ->leftJoin('catalog_probability_versions as p', 'p.id', '=', 's.probability_id')
            ->orderBy('t.sort_order')->orderBy('t.gacha_id')
            ->get(['g.public_id as id', 'v.public_id as version_id', 'p.public_id as probability_id',
                't.sort_order', 't.available', 't.show_lineup',
                DB::raw(($published ? 'NULL' : 't.conditions').' as candidate_conditions'),
                ...array_map(fn ($field) => 'v.'.$field, array_keys(V2GameCsv::DEFAULTS)),
                DB::raw("(select json_agg(pr.external_id order by vp.id) from catalog_gacha_version_prizes vp
                    join catalog_prizes pr on pr.id=vp.prize_id where vp.gacha_version_id=t.version_id and not vp.is_visible) as hidden_ids"), 't.price_points', 's.return_percent', 's.ranks',
                DB::raw('coalesce(s.prize_count,0) as count'), DB::raw(($published ? 't.id' : 'NULL').' as detail_id')])
            ->map(function ($tier) use ($returns) {
                $tier->conditions = $tier->version_id ? array_intersect_key((array) $tier, V2GameCsv::DEFAULTS)
                    : json_decode($tier->candidate_conditions, true) + V2GameCsv::DEFAULTS;
                foreach (array_keys(V2GameCsv::DEFAULTS) as $field) {
                    unset($tier->$field);
                }
                unset($tier->candidate_conditions);
                if ($returns) {
                    $tier->actual_return = $returns[$tier->price_points] ?? $returns[0];
                }
                $tier->hidden_ids = json_decode($tier->hidden_ids ?? '[]');
                $tier->ranks = json_decode($tier->ranks ?? '[]');

                return $tier;
            })->all();
    }

    public function version(array $ids): object
    {
        DB::table('game_parents')->where('id', $ids['parent_id'])->lockForUpdate()->first() ?? self::missing();

        return DB::table('catalog_gachas as g')->join('catalog_gacha_versions as v', 'g.id', '=', 'v.gacha_id')
            ->where('g.game_parent_id', $ids['parent_id'])->where('g.public_id', $ids['tier_id'])
            ->where('v.public_id', $ids['gacha_version_id'])->first(['v.*']) ?? self::missing();
    }

    public function prizes(object $version): array
    {
        $prizes = V2PrizeDisplay::rows($version->id)
            ->join('catalog_probability_entries as e', 'e.gacha_version_prize_id', '=', 'r.id')
            ->addSelect(['e.rate_units', 'r.game_rank', 'r.exchange_points', 'r.cost_price', 'r.is_visible', 'r.game_reference'])->orderBy('r.sort_order')->get();

        return ['prizes' => $prizes->map(fn ($p) => ['id' => $p->public_id, 'registered_name' => $p->registered_name,
            'display_name' => $p->display_name, 'grade_label' => $p->grade_label, 'revision' => $p->revision ?? 0,
            'rank' => $p->game_rank, 'external_id' => $p->external_id, 'exchange_points' => $p->exchange_points,
            'cost_price' => $p->cost_price, 'reference_stock' => $p->game_reference, 'is_visible' => $p->is_visible, 'percentage' => V2FixedPercentage::format($p->rate_units)])->all()];
    }

    private function parent(string $id, ?array $input): object
    {
        $p = DB::table('game_parents')->where('id', $id)->lockForUpdate()->first() ?? self::missing();
        if ($input !== null && ($input['expected_revision'] ?? null) !== $p->revision) {
            self::conflict();
        }

        return $p;
    }

    private function tier(string $parent, string $id): object
    {
        return DB::table('game_candidates as t')->join('catalog_gachas as g', 'g.id', '=', 't.gacha_id')
            ->where('t.parent_id', $parent)->where('g.public_id', $id)->lockForUpdate()->first(['t.*']) ?? self::missing();
    }

    public function read(string $op, array $ids, array $input): array
    {
        if ($op === 'Lifecycle') {
            return V2GameLifecycle::overview();
        }
        if ($op === 'List') {
            $builds = DB::table('game_builds as b')->join('game_products as g', 'g.id', '=', 'b.game_id')
                ->orderByDesc('b.created_at')->get(['b.*', DB::raw("g.key || '/' || b.version as path")]);
            foreach ($builds as $build) {
                unset($build->removal, $build->stopped_at);
                $build->interface_versions = array_map('intval', explode(',', trim($build->interface_versions, '{}')));
                $build->created_at = CarbonImmutable::parse($build->created_at)->toISOString();
            }

            $warnings = V2GameReferences::warnings();
            $schedules = DB::table('game_schedules')->whereIn('status', ['scheduled', 'processing'])->get()->keyBy('parent_id');

            return ['games' => DB::table('game_products')->orderBy('key')->get(), 'builds' => $builds,
                'parents' => DB::table('game_parents')->orderByDesc('id')->get()->map(
                    fn ($row) => $this->summary($row, $schedules) + ['stock_warnings' => $warnings->get($row->id, [])]),
                'events' => $this->events(null)];
        }
        $p = $this->parent($ids['parent_id'], $op === 'Detail' ? null : $input);
        if ($op === 'Preview') {
            return $this->csv->plan($p, $this->tier($p->id, $ids['tier_id']), $input, null);
        }
        $releases = DB::table('game_releases')->where('parent_id', $p->id)->orderByDesc('created_at')->get();

        $actual = V2GameRead::returns($p->id);

        return $this->summary($p) + [
            'how_to_play' => $p->how_to_play, 'important_notes' => $p->important_notes, 'sort_order' => $p->sort_order,
            'references' => V2GameReferences::overview($p->id),
            'current_tiers' => $p->current_id ? $this->tiers($p->current_id, true, $actual) : [],
            'description' => $p->description, 'notices' => $p->notices, 'presentation_asset_id' => $p->presentation_asset_id,
            'category_id' => $p->category_id, 'tag_ids' => DB::table('game_tags')->where('parent_id', $p->id)->pluck('tag_id'),
            'daily_limit' => $p->daily_limit, 'publish_start_at' => CarbonImmutable::parse($p->publish_start_at)->toISOString(),
            'publish_end_at' => $p->publish_end_at ? CarbonImmutable::parse($p->publish_end_at)->toISOString() : null,
            'source_id' => $p->source_id, 'rank_ids' => json_decode($p->rank_ids), 'build_id' => $p->build_id,
            'tiers' => $this->tiers($p->id, false), 'events' => $this->events($p->id), 'issues' => $this->release->issues($p),
            'releases' => $releases->map(fn ($r) => ['id' => $r->id, 'build_id' => $r->build_id,
                'rank_ids' => json_decode($r->rank_ids), 'tiers' => $this->tiers($r->id, true)]),
        ];
    }

    public static function masters(array $ids): array
    {
        $masters = DB::table('catalog_rank_masters')->whereIn('public_id', $ids)->where('status', 'active')
            ->whereNotNull('current_revision_id')->orderBy('id')->lockForUpdate()->get()->keyBy('public_id');
        if ($masters->count() !== 6) {
            self::invalid('有効なランクを6つ指定してください。');
        }

        return array_map(fn ($id) => $masters[$id], $ids);
    }

    private function validate(array $input, array $rules): void
    {
        $names = array_filter(array_keys($rules), fn ($key) => ! str_contains($key, '.'));
        if (array_diff(array_keys($input), $names) || array_diff($names, array_keys($input))
            || Validator::make($input, $rules)->fails()) {
            self::invalid();
        }
        foreach ($input as $key => $value) {
            if ((str_ends_with($key, '_at') && $value !== null
                    && ! preg_match('/\A\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?(?:Z|[+-]\d\d:\d\d)\z/', $value))
                || (is_string($value) && (str_contains($value, "\0") || $value !== strip_tags($value)))
                || (str_contains($rules[$key], 'integer') && ! is_int($value))
                || (str_contains($rules[$key], 'boolean') && ! is_bool($value))) {
                self::invalid();
            }
        }
    }

    private function registry(string $op, array $ids, array $input, string $actor): object
    {
        $id = $ids['build_id'] ?? (string) Str::uuid7();
        $revision = 1;
        if ($op === 'Register') {
            $this->validate($input, ['key' => 'required|string|regex:/\A[a-z0-9-]{1,32}\z/', 'name' => 'required|string|max:191']);
            $ok = DB::table('game_products')->insertOrIgnore(['id' => $id] + $input);
        } elseif ($op === 'Build') {
            $this->validate($input, ['game_id' => 'bail|required|uuid|exists:game_products,id',
                'version' => 'required|string|not_in:.,..|regex:/\A[0-9A-Za-z._-]{1,32}\z/',
                'interface_versions' => 'required|array|list', 'interface_versions.*' => 'integer|min:1|max:2147483647|distinct',
                'memo' => 'nullable|string|max:2000']);
            foreach ($input['interface_versions'] as $number) {
                if (! is_int($number)) {
                    self::invalid();
                }
            }
            $input['interface_versions'] = '{'.implode(',', $input['interface_versions']).'}';
            $ok = DB::table('game_builds')->insertOrIgnore(['id' => $id, 'registered_by' => $actor] + $input);
        } else {
            $this->validate($input, ['expected_revision' => 'required|integer', 'enabled' => 'required|boolean']);
            $build = DB::table('game_builds')->where('id', $id)->lockForUpdate()->first() ?? self::missing();
            if ($build->revision !== $input['expected_revision'] || $build->removal
                || (! $input['enabled'] && DB::table('game_parents')->where('recovery_id', $id)->exists())) {
                self::conflict();
            }
            if (! $input['enabled'] && DB::table('game_releases as r')->where('r.build_id', $id)
                ->whereRaw("(exists(select from game_parents where current_id=r.id)
                    or exists(select from game_schedules where release_id=r.id and status in ('scheduled','processing')))")->exists()) {
                self::conflict('公開中または予約中の版です。');
            }
            $revision = $build->revision + 1;
            $ok = DB::table('game_builds')->where('id', $id)->update(['enabled' => $input['enabled'],
                'stopped_at' => $input['enabled'] ? null : ($build->stopped_at ?? DB::raw('clock_timestamp()')), 'revision' => $revision]);
        }
        if (! $ok) {
            self::conflict('登録済みです。');
        }
        self::event(null, $actor, $op, $id.($op === 'Enable' ? ($input['enabled'] ? ' ON' : ' OFF') : ''));

        return (object) ['id' => $id, 'revision' => $revision, 'warnings' => []];
    }

    private function settings(string $id, ?object $parent, array $input): void
    {
        $input += ['how_to_play' => $parent?->how_to_play, 'important_notes' => $parent?->important_notes,
            'sort_order' => $parent?->sort_order ?? 0];
        $this->validate($input, ['how_to_play' => 'nullable|string|max:10000', 'important_notes' => 'nullable|string|max:10000',
            'sort_order' => 'required|integer|min:0|max:2147483647', 'title' => 'required|string|max:191', 'description' => 'nullable|string|max:10000',
            'notices' => 'nullable|string|max:10000', 'presentation_asset_id' => 'required|uuid', 'category_id' => 'nullable|uuid',
            'tag_ids' => 'array|list|max:100', 'tag_ids.*' => 'uuid|distinct', 'rank_ids' => 'required|array|list|size:6',
            'rank_ids.*' => 'uuid|distinct', 'daily_limit' => 'required|integer|min:0|max:2147483647', 'build_id' => 'nullable|uuid',
            'publish_start_at' => 'required|string|date', 'publish_end_at' => 'nullable|string|date|after:publish_start_at']);
        $schedule = $this->release->pending($id, true);
        if ($schedule && ! $this->release->within((object) $input, $schedule->scheduled_at)) {
            self::conflict('公開期間に予約日時を含めてください。');
        }
        if ($input['build_id']) {
            $this->release->build($input['build_id']);
        }
        if (! DB::table('catalog_presentation_assets')->where('public_id', $input['presentation_asset_id'])
            ->whereNull('archived_at')->where('media_type', 'image')->where('is_public', true)->sharedLock()->exists()) {
            self::invalid('サムネイル画像を確認してください。');
        }
        $tags = $input['tag_ids'];
        foreach (['catalog_categories' => array_filter([$input['category_id']]), 'catalog_tags' => $tags] as $table => $refs) {
            if (DB::table($table)->whereIn('public_id', $refs)->whereNull('archived_at')->where('is_visible', true)
                ->orderBy('id')->sharedLock()->get()->count() !== count($refs)) {
                self::invalid();
            }
        }
        self::masters($input['rank_ids']);
        unset($input['tag_ids']);
        $input['rank_ids'] = json_encode($input['rank_ids']);
        if ($parent) {
            DB::table('game_parents')->where('id', $id)->update($input);
            DB::table('game_tags')->where('parent_id', $id)->delete();
        } else {
            DB::table('game_parents')->insert(['id' => $id] + $input);
        }
        foreach ($tags as $tag) {
            DB::table('game_tags')->insert(['parent_id' => $id, 'tag_id' => $tag]);
        }
    }

    public function write(string $op, array $ids, array $input, Admin $admin): object
    {
        $actor = $admin->public_id;
        if ($op === 'Retire') {
            $this->validate($input, ['expected_revision' => 'required|integer', 'transition' => 'required|in:pending,deleted',
                'files_removed' => 'required|boolean']);

            return V2GameLifecycle::retire($ids['build_id'], $input, $actor);
        }
        if (in_array($op, ['Register', 'Build', 'Enable'], true)) {
            return $this->registry($op, $ids, $input, $actor);
        }
        $id = $ids['parent_id'] ?? (string) Str::uuid7();
        $p = $op === 'Create' ? null : $this->parent($id, $input);
        if ($p?->ended && ! in_array($op, ['Recovery', 'Confirm', 'Probe'], true)) {
            self::conflict('終了済みです。');
        }
        $revision = ($p?->revision ?? 0) + 1;
        $warnings = [];
        $detail = $ids['tier_id'] ?? '';
        if ($op === 'Import') {
            $plan = $this->csv->plan($p, $this->tier($id, $detail), $input, $admin);
            $warnings = $plan['warnings'];
            $detail .= ' '.$plan['plan_checksum'];
        } else {
            if ($p) {
                unset($input['expected_revision']);
            }
            if ($op === 'Create' || $op === 'Edit') {
                $this->settings($id, $p, $input);
                $detail = '上限 '.($p->daily_limit ?? '未設定').' → '.$input['daily_limit'];
            } elseif ($op === 'Confirm') {
                $detail = V2GameLifecycle::confirm($p, $input, $actor);
            } elseif ($op === 'Recovery') {
                $this->validate($input, ['recovery_id' => 'nullable|uuid']);
                $detail = V2GameLifecycle::recovery($p, $input['recovery_id'], $this->release->pending($p->id, true));
            } elseif ($op === 'Probe') {
                $detail = V2GameProbe::apply($p, $input);
            } elseif ($op === 'Reference') {
                $this->validate($input, ['external_id' => 'required|string', 'action' => 'required|in:set,add,clear,restart',
                    'value' => 'nullable', 'expected_remaining' => 'nullable']);
                $detail = V2GameReferences::direct($id, $input);
            } elseif ($op === 'Act') {
                $op = $input['action'] ?? '';
                $rules = ['action' => 'required|string'];
                if (in_array($op, ['publish', 'schedule'], true) && array_key_exists('references', $input)) {
                    $rules['references'] = 'array|list|max:4000';
                }
                if ($op === 'switch') {
                    $rules['build_id'] = 'required|uuid';
                }
                if ($op === 'schedule' || ($op === 'switch' && isset($input['scheduled_at']))) {
                    $rules['scheduled_at'] = 'required|string|date';
                }
                $this->validate($input, $rules);
                $detail = $this->release->act($p, $op, $input, $actor);
            } else {
                $rules = ['available' => 'required|boolean', 'sort_order' => 'required|integer|min:0|max:2147483647'];
                if (array_key_exists('show_lineup', $input)) {
                    $rules['show_lineup'] = 'required|boolean';
                }
                if ($op === 'AddTier') {
                    $this->csv->configure($p, (object) ['version_id' => null, 'conditions' => '{}'], $input, $admin);
                    $rules['conditions'] = 'required|string';
                    $this->validate($input, $rules + ['price_points' => 'required|integer|min:1|max:2147483647']);
                    $detail = (string) Str::uuid7();
                    $code = str_replace('-', '', $detail);
                    $gacha = DB::table('catalog_gachas')->insertGetId([
                        'game_parent_id' => $id, 'gacha_type' => 'game', 'public_id' => $detail,
                        'public_code' => app(V2GachaPublicCodeGenerator::class)->unique(),
                        'code' => 'game_'.substr($code, 0, 26), 'slug' => 'game-'.substr($code, 0, 26),
                    ]);
                    DB::table('game_candidates')->insert(['parent_id' => $id, 'gacha_id' => $gacha] + $input);
                } else {
                    $tier = $this->tier($id, $detail);
                    if ($op !== 'RemoveTier') {
                        $this->csv->configure($p, $tier, $input, $admin);
                        if (isset($input['conditions'])) {
                            $rules['conditions'] = 'required|string';
                        }
                    }
                    $this->validate($input, $op === 'RemoveTier' ? [] : $rules);
                    $query = DB::table('game_candidates')->where('gacha_id', $tier->gacha_id);
                    $op === 'RemoveTier' ? $query->delete() : $query->update($input);
                }
            }
        }
        if ($p) {
            DB::table('game_parents')->where('id', $id)->update(['revision' => $revision]);
        }
        self::event($id, $actor, $op, $detail);

        return (object) compact('id', 'revision', 'warnings');
    }
}
