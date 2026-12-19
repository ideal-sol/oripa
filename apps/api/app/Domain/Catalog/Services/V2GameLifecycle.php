<?php

namespace App\Domain\Catalog\Services;

use Carbon\CarbonImmutable;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Validator;

final class V2GameLifecycle
{
    private const CHECKS = ['sale_storage', 'sale_rounds', 'open_frames', 'sale_interface',
        'recovery_storage', 'recovery_rounds', 'recovery_interface'];

    public static function sources(object $parent): array
    {
        $used = DB::table('game_exposures')->where('parent_id', $parent->id)
            ->whereRaw("last_use > clock_timestamp() - interval '720 hours'")->pluck('build_id');
        if ($parent->current_id) {
            $used->push(DB::table('game_releases')->where('id', $parent->current_id)->value('build_id'));
        }

        return $used->unique()->sort()->values()->all();
    }

    // Only execution acquires build locks, after the parent and any scheduled job.
    private static function entranceIssue(string $sale, ?string $recovery, bool $lock): ?string
    {
        $ids = array_unique(array_filter([$sale, $recovery]));
        $builds = DB::table('game_builds')->whereIn('id', $ids)->orderBy('id')
            ->when($lock, fn ($q) => $q->lockForUpdate())
            ->get(['id', 'enabled', 'removal', DB::raw('1=ANY(interface_versions) AS supported')])->keyBy('id');
        foreach (['販売版' => $sale, '復旧版' => $recovery] as $role => $id) {
            if (! $id) {
                continue;
            }
            $build = $builds->get($id);
            if (! $build?->enabled || $build->removal) {
                return $role.'は使用できません。「ゲームと版」で使用状況を確認し、使用可能な版を選び直してください。';
            }
            if (! $build->supported) {
                return $role.'が通信仕様1に未対応です。通信仕様1に対応する'.$role.'を選び直してください。';
            }
        }

        return null;
    }

    public static function issue(object $p, string $sale, ?string $recovery, bool $lock): ?string
    {
        if ($issue = self::entranceIssue($sale, $recovery, $lock)) {
            return $issue;
        }
        $sources = self::sources($p);
        if (count(array_unique(array_filter([...$sources, $sale, $recovery]))) === 1) {
            return null;
        }

        $confirmed = DB::table('game_confirmations')->where(['parent_id' => $p->id, 'sale_id' => $sale])
            ->where('recovery_id', $recovery)->where('source_ids', json_encode($sources))->exists();

        return $confirmed ? null : '販売版と復旧版の互換確認が必要です。「ゲームと版」で候補の販売版、復旧版、対象の保存形式を確認して記録してください。';
    }

    public static function confirm(object $p, array $input, string $actor): string
    {
        $rules = ['sale_id' => 'required|uuid', 'recovery_id' => 'present|nullable|uuid',
            'confirmed' => 'required|boolean', 'source_ids' => 'present|array|list', 'source_ids.*' => 'uuid|distinct',
            'measures' => 'required|array:'.implode(',', self::CHECKS), 'measures.*.*' => 'string|in:a,b,c'];
        foreach (self::CHECKS as $name) {
            $rules['measures.'.$name] = 'present|array|list';
        }
        if (Validator::make($input, $rules)->fails() || count($input) !== 5 || $input['confirmed'] !== true) {
            V2GameCatalog::invalid();
        }
        foreach ($input['measures'] as $name => $items) {
            if (count(array_unique($items)) !== count($items)
                || (in_array('c', $items, true) && (! str_starts_with($name, 'recovery_') || ! $input['recovery_id']))) {
                V2GameCatalog::invalid('復旧版の指定は販売版の互換確認を代替できません。');
            }
        }
        $sale = $input['sale_id'];
        $recovery = $input['recovery_id'];
        sort($input['source_ids']);
        if (self::entranceIssue($sale, $recovery, true) !== null || self::sources($p) !== $input['source_ids']) {
            V2GameCatalog::conflict('版の組と通信仕様を確認し直してください。');
        }
        $ids = array_unique(array_filter([...$input['source_ids'], $sale, $recovery]));
        $formats = DB::table('game_builds as b')->join('game_products as g', 'g.id', '=', 'b.game_id')
            ->whereIn('b.id', $ids)->orderBy('b.id')->selectRaw("g.key || '/' || b.version AS format")->pluck('format');
        DB::table('game_confirmations')->insert(['parent_id' => $p->id, 'sale_id' => $sale, 'recovery_id' => $recovery,
            'actor' => $actor, 'formats' => $formats->toJson(), 'source_ids' => json_encode($input['source_ids']),
            'measures' => json_encode($input['measures'])]);

        return $sale.' '.($recovery ?? '-');
    }

    public static function recovery(object $p, ?string $id, ?object $job): string
    {
        $sales = DB::table('game_releases')->whereIn('id', array_filter([$p->current_id, $job?->release_id]))
            ->pluck('build_id')->unique();
        if ($sales->isEmpty() && $p->build_id) {
            $sales->push($p->build_id);
        }
        if ($sales->isEmpty()) {
            V2GameCatalog::conflict('先に販売版を指定してください。');
        }
        foreach ($sales as $sale) {
            if ($issue = self::issue($p, $sale, $id, true)) {
                V2GameCatalog::conflict($issue);
            }
        }
        DB::table('game_parents')->where('id', $p->id)->update(['recovery_id' => $id]);

        return $id ?? 'clear';
    }

    private static function usage(object $b): array
    {
        $time = DB::scalar('SELECT clock_timestamp()');
        $parents = DB::table('game_parents as p')->join('game_releases as r', 'p.current_id', '=', 'r.id')
            ->where('r.build_id', $b->id)->selectRaw('p.id,game_state(p,?) AS state', [$time])->get();
        $current = $parents->where('state', '!=', 'ended')->pluck('id')->all();
        $last = $parents->where('state', 'ended')->pluck('id')->all();
        $scheduled = DB::table('game_schedules as j')->join('game_releases as r', 'r.id', '=', 'j.release_id')
            ->whereIn('j.status', ['scheduled', 'processing'])->where('r.build_id', $b->id)->pluck('j.parent_id')->all();
        $recovery = DB::table('game_parents')->where('recovery_id', $b->id)->pluck('id')->all();
        $expires = DB::table('game_spin_keys as k')->join('game_rounds as w', 'w.key_id', '=', 'k.id')
            ->join('game_details as d', 'd.id', '=', 'w.detail_id')->join('game_releases as r', 'r.id', '=', 'd.release_id')
            ->where('r.build_id', $b->id)->where('k.recovery_expires_at', '>', $time)->max('k.recovery_expires_at');
        $elapsed = $b->stopped_at && CarbonImmutable::parse($b->stopped_at)->utc()->addDays(31)->lte($time);

        return compact('current', 'scheduled', 'last', 'recovery', 'elapsed') + ['build_id' => $b->id,
            'status' => $b->removal ?? ($b->enabled ? 'enabled' : 'stopped'),
            'stopped_at' => $b->stopped_at, 'expires_at' => $expires,
            'can_queue' => ! $b->enabled && ! $b->removal && $elapsed && ! $current && ! $scheduled && ! $last && ! $recovery && ! $expires];
    }

    public static function retire(string $id, array $input, string $actor): object
    {
        $b = DB::table('game_builds')->where('id', $id)->lockForUpdate()->first();
        if (! $b || $b->revision !== $input['expected_revision']) {
            V2GameCatalog::conflict();
        }
        $next = $input['transition'];
        if ($next === 'pending' ? ($input['files_removed'] || ! self::usage($b)['can_queue'])
            : ($b->removal !== 'pending' || ! $input['files_removed'])) {
            V2GameCatalog::conflict('削除の条件または手動削除の完了を確認してください。');
        }
        $revision = $b->revision + 1;
        DB::table('game_builds')->where('id', $id)->update(['removal' => $next, 'revision' => $revision]);
        V2GameCatalog::event(null, $actor, 'Retire', $id.' '.$next);

        return (object) ['id' => $id, 'revision' => $revision, 'warnings' => []];
    }

    public static function overview(): array
    {
        $parents = DB::table('game_parents as p')->leftJoin('game_releases as r', 'r.id', '=', 'p.current_id')
            ->get(['p.id', 'p.current_id', 'p.recovery_id', 'r.build_id as sale_id']);
        $history = DB::table('game_confirmations')->orderByDesc('id')->get()->map(function ($row) {
            unset($row->id);
            $row->confirmed_at = CarbonImmutable::parse($row->confirmed_at)->toISOString();
            foreach (['source_ids', 'formats', 'measures'] as $key) {
                $row->$key = json_decode($row->$key);
            }

            return $row;
        });

        return ['parents' => $parents->map(fn ($p) => ['parent_id' => $p->id, 'sale_id' => $p->sale_id,
            'recovery_id' => $p->recovery_id, 'source_ids' => self::sources($p)]),
            'builds' => DB::table('game_builds')->get()->map(self::usage(...)), 'confirmations' => $history];
    }
}
