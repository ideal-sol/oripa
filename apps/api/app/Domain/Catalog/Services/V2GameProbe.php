<?php

namespace App\Domain\Catalog\Services;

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
        } elseif ($mode === 'shipping_minimum') {
            DB::table('shipping_minimum_point_settings')->where('id', 1)->update(['minimum_points' => 1,
                'revision' => DB::raw('revision+1'), 'updated_at' => DB::raw('clock_timestamp()')]);
        } elseif (in_array($mode, ['sms_off', 'sms_on'], true)) {
            DB::table('users')->where('id', $user)->lockForUpdate()->firstOrFail();
            $phone = DB::table('user_phone_numbers')->where('user_id', $user)->whereNotNull('verified_at');
            if (! $phone->update(['revoked_at' => $mode === 'sms_on' ? null : DB::raw('clock_timestamp()')])) {
                V2GameCatalog::invalid('検証用の認証済み電話番号が必要です。');
            }
        } else {
            $tier = $mode === 'fixed' ? $input['tier_id'] : null;
            if ($tier && ! DB::table('catalog_gachas as g')->join('catalog_prizes as p', 'p.gacha_id', '=', 'g.id')
                ->where('g.game_parent_id', $parent->id)->where('g.public_id', $tier)->where('p.public_id', $input['prize_id'])->exists()) {
                V2GameCatalog::invalid();
            }
            DB::table('game_probes')->where($key)->when($mode !== 'clear',
                fn ($q) => $q->where('mode', $mode)->where('tier_id', $tier))->update(['active' => false]);
            if ($mode !== 'clear') {
                DB::table('game_probes')->insert($key + ['id' => $id, 'mode' => $mode, 'tier_id' => $tier,
                    'prize_id' => $tier ? $input['prize_id'] : null, 'seed' => $input['seed'] ?? null]);
            }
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
