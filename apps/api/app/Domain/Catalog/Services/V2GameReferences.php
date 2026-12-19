<?php

namespace App\Domain\Catalog\Services;

use App\Support\V2ExternalId;
use Illuminate\Support\Facades\DB;

final class V2GameReferences
{
    // All writers already hold the parent lock. It also serializes absent keys.
    private static function rows(string $parent, bool $lock = false)
    {
        return DB::table('game_references')->where('parent_id', $parent)->orderBy('external_id')
            ->when($lock, fn ($q) => $q->lockForUpdate())->get()->keyBy('external_id');
    }

    private static function candidate(string $parent)
    {
        return DB::table('game_candidates as t')
            ->join('catalog_gacha_version_prizes as v', 'v.gacha_version_id', '=', 't.version_id')
            ->join('catalog_prizes as p', 'p.id', '=', 'v.prize_id')->where('t.parent_id', $parent)
            ->groupBy('p.external_id')->orderBy('p.external_id')
            ->selectRaw('p.external_id, max(v.game_reference) as value')->get()->keyBy('external_id');
    }

    private static function present(string $id, ?object $row, ?object $candidate = null, ?object $pending = null): array
    {
        return ['external_id' => $id, 'status' => $row?->status ?? 'never', 'remaining' => $row?->remaining,
            'overdraw' => max(0, -($row?->remaining ?? 0)), 'candidate' => $candidate !== null,
            'csv_value' => $candidate?->value, 'pending_action' => $pending?->action, 'pending_value' => $pending?->value];
    }

    public static function overview(string $parent): array
    {
        $pending = DB::table('game_schedules as s')->join('game_releases as r', 'r.id', '=', 's.release_id')
            ->where('s.parent_id', $parent)->whereIn('s.status', ['scheduled', 'processing'])->value('r.reference_plan');
        $plan = collect(json_decode($pending ?? '[]'))->keyBy('external_id');
        $rows = self::rows($parent);
        $candidate = self::candidate($parent);

        return $candidate->union($rows)->union($plan)->keys()->sort(SORT_STRING)->values()->map(
            fn ($id) => self::present((string) $id, $rows->get($id), $candidate->get($id), $plan->get($id))
        )->all();
    }

    public static function warnings()
    {
        return DB::table('game_references')->where('remaining', '<=', 0)->orderBy('external_id')->get()
            ->groupBy('parent_id')->map(fn ($rows) => $rows->map(fn ($row) => self::present($row->external_id, $row))->all());
    }

    private static function key(array $entry): string
    {
        $id = V2ExternalId::normalize($entry['external_id'] ?? null, new \App\Domain\Catalog\Exceptions\V2CatalogException('GAME_INVALID', 422, '管理IDが不正です。'));

        return $id ?? V2GameCatalog::invalid();
    }

    private static function amount(mixed $value, bool $required): void
    {
        if ($required ? (! is_int($value) || $value < 0 || $value > 2147483647) : $value !== null) {
            V2GameCatalog::invalid('在庫参考値は0から2147483647の整数で指定してください。');
        }
    }

    public static function freeze(string $parent, array $instructions): string
    {
        $csv = self::candidate($parent);
        $rows = self::rows($parent);
        $selected = [];
        foreach ($instructions as $entry) {
            if (! is_array($entry) || count($entry) !== 3 || ! is_string($entry['external_id'] ?? null)
                || ! isset($entry['action']) || ! array_key_exists('value', $entry)) {
                V2GameCatalog::invalid();
            }
            $id = self::key($entry);
            $type = $entry['action'];
            self::amount($entry['value'], $type === 'restart');
            $status = $rows->get($id)?->status;
            if (! $csv->has($id) || isset($selected[$id]) || ! match ($type) {
                'clear' => true,
                'restart' => $status === 'cleared',
                'reset' => $status === 'active' && $csv->get($id)->value !== null,
                default => false,
            }) {
                V2GameCatalog::invalid('管理状態とCSVの指定を確認してください。');
            }
            $selected[$id] = $entry;
        }
        $plan = [];
        foreach ($csv as $id => $candidate) {
            $initial = ($rows->get($id)?->status ?? 'never') === 'never' && $candidate->value !== null;
            $action = $selected[$id]['action'] ?? ($initial ? 'initialize' : 'keep');
            $value = match ($action) {
                'restart' => $selected[$id]['value'],
                'reset', 'initialize' => $candidate->value,
                default => null,
            };
            $plan[] = ['external_id' => $candidate->external_id, 'csv' => $candidate->value] + compact('action', 'value');
        }

        return json_encode($plan, JSON_THROW_ON_ERROR);
    }

    public static function apply(string $parent, string $release): void
    {
        $r = DB::table('game_releases')->where('id', $release)->where('parent_id', $parent)->firstOrFail();
        if ($r->reference_plan === null || ! DB::table('game_reference_applications')->insertOrIgnore(['release_id' => $release])) {
            return;
        }
        $rows = self::rows($parent, true);
        $changes = $log = [];
        foreach (json_decode($r->reference_plan, flags: JSON_THROW_ON_ERROR) as $entry) {
            $id = $entry->external_id;
            $before = $rows->get($id);
            $status = $before?->status ?? 'never';
            $remaining = $before?->remaining;
            $result = 'applied';
            if ($entry->action === 'clear') {
                $status = 'cleared';
                $remaining = null;
            } elseif ($entry->action === 'keep') {
                $result = 'kept';
            } elseif (($entry->action === 'reset' && $status !== 'active')
                || ($entry->action === 'initialize' && $status !== 'never')) {
                $result = 'skipped_'.$status;
            } else {
                $status = 'active';
                $remaining = $entry->value;
            }
            $changes[] = ['parent_id' => $parent, 'external_id' => $id] + compact('status', 'remaining');
            $log[] = ['instruction' => $entry, 'before' => [$before?->status ?? 'never', $before?->remaining],
                'after' => [$status, $remaining], 'result' => $result];
        }
        DB::table('game_references')->upsert($changes, ['parent_id', 'external_id'], ['status', 'remaining']);
        V2GameCatalog::event($parent, $r->reference_actor, 'reference_apply', $release.' '.json_encode($log, JSON_THROW_ON_ERROR));
    }

    public static function direct(string $parent, array $input): string
    {
        $id = self::key($input);
        $action = $input['action'];
        $amount = $input['value'];
        self::amount($amount, $action !== 'clear');
        $query = DB::table('game_references')->where('parent_id', $parent)->where('external_id', $id);
        $row = $query->lockForUpdate()->first();
        $before = $row?->status ?? 'never';
        if ($row?->remaining !== $input['expected_remaining']) {
            V2GameCatalog::conflict('残数が変わりました。再取得してください。');
        }
        if ($before !== ($action === 'restart' ? 'cleared' : 'active')) {
            V2GameCatalog::invalid('管理状態を確認してください。');
        }
        $remaining = $action === 'add' ? $row->remaining + $amount : $amount;
        if ($remaining > 2147483647 || ($action === 'add' && ! $amount)) {
            V2GameCatalog::invalid('補充数と補充後の残数を確認してください。');
        }
        $status = $action === 'clear' ? 'cleared' : 'active';
        $query->update(compact('status', 'remaining'));

        return json_encode(['external_id' => $id, 'action' => $action, 'value' => $amount,
            'before' => [$before, $row->remaining], 'after' => [$status, $remaining], 'result' => 'applied'], JSON_THROW_ON_ERROR);
    }
}
