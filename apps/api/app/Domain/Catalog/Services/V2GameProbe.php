<?php

namespace App\Domain\Catalog\Services;

use App\Domain\Draw\Services\V2GameSelection;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Validator;
use Illuminate\Support\Str;

final class V2GameProbe
{
    public static function enabled(): bool
    {
        return app()->environment('testing', 'local') && config('v2_draw.game_probes') === true;
    }

    public static function modes(string $parent, int $user, ?string $tier = null): array
    {
        if (! self::enabled()) {
            return [];
        }

        return DB::table('game_probes')->where(['parent_id' => $parent, 'user_id' => $user, 'active' => true])
            ->when($tier, fn ($q) => $q->where(fn ($q) => $q->whereNull('tier_id')->orWhere('tier_id', $tier)))
            ->get()->keyBy('mode')->all();
    }

    public static function recordStaleTargets(string $parent, string $release): void
    {
        if (! self::enabled()) {
            return;
        }

        $members = V2GameSelection::published($release)->whereColumn('g.public_id', 'probe.tier_id')
            ->whereColumn('p.public_id', 'probe.prize_id')->whereColumn('d.parent_id', 'probe.parent_id');
        $stale = DB::table('game_probes as probe')->where(['parent_id' => $parent, 'mode' => 'fixed', 'active' => true])
            ->whereNotExists($members)->pluck('id');
        foreach ($stale as $id) {
            V2GameCatalog::event($parent, null, 'ProbeStale',
                $id.' 公開中の抽選表に固定した段または景品がありません。固定景品を再設定するか検証設定を明示的に解除してください。');
        }
    }

    public static function apply(object $parent, array $input): string
    {
        $rules = ['user_id' => 'required|uuid', 'mode' => 'required|string|in:fixed,fail_debit,delay,short_storage,hold_exchange,fail_exchange,sms_off,sms_on,shipping_minimum,expire,purge,clear',
            'round_id' => 'required_if:mode,expire,purge|uuid', 'tier_id' => 'required_if:mode,fixed|uuid',
            'prize_id' => 'required_if:mode,fixed|uuid', 'seed' => 'integer|min:1|max:2147483647'];
        if (! self::enabled() || array_diff_key($input, $rules) || Validator::make($input, $rules)->fails()) {
            V2GameCatalog::invalid();
        }
        $user = DB::table('users')->where('public_id', $input['user_id'])->value('id') ?? V2GameCatalog::invalid();
        $mode = $input['mode'];
        $key = ['parent_id' => $parent->id, 'user_id' => $user];
        $id = (string) Str::uuid7();
        if (in_array($mode, ['expire', 'purge'], true)) {
            $spin = DB::table('game_spin_keys')->where($key)->where('round_id', $input['round_id'])
                ->lockForUpdate()->first() ?? V2GameCatalog::invalid();
            if ($mode === 'expire') {
                DB::table('game_spin_keys')->where('id', $spin->id)->update(['recovery_expires_at' => DB::raw('clock_timestamp()')]);
            } elseif (! self::purge($spin->id)) {
                V2GameCatalog::conflict();
            }
        } else {
            // The parent serializes publication and configuration. The member also
            // serializes changes with exchanges, recovery reads and shipping.
            DB::table('users')->where('id', $user)->lockForUpdate()->firstOrFail();
            $tier = $mode === 'fixed' ? $input['tier_id'] : null;
            if ($tier && (! $parent->current_id || ! V2GameSelection::published($parent->current_id)
                ->where(['d.parent_id' => $parent->id, 'g.public_id' => $tier, 'p.public_id' => $input['prize_id']])->exists())) {
                V2GameCatalog::invalid('公開中の段と抽選表にある景品を選び直してください。');
            }
            DB::table('game_probes')->where($key)->where('active', true)->when($mode !== 'clear',
                fn ($q) => $q->where('mode', $mode === 'sms_on' ? 'sms_off' : $mode)->where('tier_id', $tier))
                ->update(['active' => false]);
            // Inactive rows link even a repeated clear to its audit event and subject.
            DB::table('game_probes')->insert($key + ['id' => $id, 'mode' => $mode, 'tier_id' => $tier,
                'active' => ! in_array($mode, ['clear', 'sms_on'], true),
                'prize_id' => $tier ? $input['prize_id'] : null, 'seed' => $input['seed'] ?? null]);
        }

        return $mode.' '.$id;
    }

    public static function purge(?int $id = null): int
    {
        return DB::transaction(function () use ($id) {
            $ids = DB::table('game_spin_keys as k')->whereRaw('k.recovery_expires_at <= clock_timestamp()')
                ->whereExists(fn ($q) => $q->selectRaw('1')->from('game_recovery')->whereColumn('round_id', 'k.round_id'))
                ->when($id, fn ($q) => $q->where('k.id', $id))->orderBy('k.id')->limit(500)
                ->lock('FOR UPDATE SKIP LOCKED')->pluck('k.round_id');
            DB::table('game_actions')->whereIn('round_id', $ids)->delete();

            return DB::table('game_recovery')->whereIn('round_id', $ids)->delete();
        });
    }
}
