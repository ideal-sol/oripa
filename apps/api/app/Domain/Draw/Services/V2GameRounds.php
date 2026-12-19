<?php

namespace App\Domain\Draw\Services;

use App\Domain\Catalog\Services\V2GameProbe;
use App\Domain\Identity\Exceptions\V2AuthenticationException;
use App\Domain\Identity\Services\V2SmsVerificationService;
use App\Domain\Point\Services\V2CurrentUserPointReadService;
use App\Models\V2\GachaDrawState;
use App\Models\V2\User;
use Carbon\CarbonImmutable;
use Illuminate\Support\Facades\DB;

final class V2GameRounds
{
    public function __construct(
        private V2DrawTransactionRunner $transactions,
        private V2DrawService $draws,
        private V2DrawEligibilityService $eligibility,
        private V2SmsVerificationService $sms,
        private V2CurrentUserPointReadService $points,
        private V2GameCards $cards
    ) {}

    public function playerKey(User $user, string $parent): string
    {
        $secret = config('v2_draw.player_key');
        if (! is_string($secret) || strlen($secret) < 32) {
            throw new V2AuthenticationException('GAME_UNAVAILABLE', 503);
        }

        return rtrim(strtr(base64_encode(hash_hmac('sha256', $user->public_id.':'.$parent, $secret, true)), '+/', '-_'), '=');
    }

    public static function error(string $code, array $input, array $extra = []): array
    {
        $message = match ($code) {
            'PLAYER_MISMATCH' => 'ゲームに接続し直してください。',
            'INSUFFICIENT_BALANCE' => 'コインが足りません。',
            'BET_UNAVAILABLE' => 'この段は現在選べません。',
            'NOT_ELIGIBLE' => 'ご利用条件を満たしていません。',
            'SMS_REQUIRED' => '電話番号の認証が必要です。',
            'REQUEST_MISMATCH' => '受付済みの内容と一致しません。',
            'ROUND_NOT_FOUND' => 'この抽選は成立していません。',
            'CONVERT_FAILED' => '交換できませんでした。景品は保有中です。',
            'ROUND_EXPIRED' => 'この回の再開期限を過ぎました。今回の追加消費はありません。',
            'RESULT_PENDING' => '結果を確認中です。時間をおいてもう一度確認してください。',
        };

        return ['outcome' => 'error', 'code' => $code, 'message' => $message]
            + array_intersect_key($input, array_flip(['spinRequestId', 'roundId']))
            + (in_array($code, ['RESULT_PENDING', 'PLAYER_MISMATCH'], true) ? [] : $extra);
    }

    private function member(User $user): User
    {
        $locked = User::query()->whereKey($user->id)->lockForUpdate()->firstOrFail();
        DB::table('user_phone_numbers')->where('user_id', $user->id)->orderBy('id')->lockForUpdate()->get(['id']);
        DB::table('game_balances')->where('user_id', $user->id)->lockForUpdate()->first();
        DB::table('wallets')->where('user_id', $user->id)->lockForUpdate()->first();
        DB::table('point_lots')->where('user_id', $user->id)->whereColumn('remaining_amount', '>', 'reserved_amount')
            ->orderBy('id')->lockForUpdate()->get(['id']);

        return $locked;
    }

    private function balance(User $user, CarbonImmutable $at, bool $optional = false): array
    {
        try {
            return DB::transaction(function () use ($user, $at) {
                $coin = $this->points->wallet($user, $at)['total_points'];
                $seq = DB::scalar('INSERT INTO game_balances(user_id,seq) VALUES (?,1)
                    ON CONFLICT(user_id) DO UPDATE SET seq=game_balances.seq+1 RETURNING seq', [$user->id]);

                return ['balanceCoin' => $coin, 'balanceSeq' => $seq];
            });
        } catch (\Throwable $failure) {
            if (! $optional) {
                throw $failure;
            }

            return [];
        }
    }

    public function connect(User $user, string $id, string $key, string $op): array
    {
        try {
            return DB::transaction(function () use ($user, $id, $key, $op) {
                $query = DB::table('game_parents')->where('id', $id);
                $p = $query->lockForUpdate()->first();
                if (! $p?->current_id) {
                    throw new V2AuthenticationException('GAME_NOT_FOUND', 404);
                }
                $user = $this->member($user);
                $at = self::clock();
                $out = ['outcome' => $op, 'playerKey' => $key] + $this->balance($user, $at);
                if ($op === 'balance') {
                    return $out;
                }
                // Period boundaries are materialized once under the same parent lock as publication.
                if (DB::scalar('SELECT game_state(p,?) FROM game_parents p WHERE id=?', [$at->toISOString(), $id]) !== $p->public_state) {
                    DB::table('game_parents')->where('id', $id)->update(['public_state' => DB::raw('public_state')]);
                    $p = $query->first();
                }
                $recovery = $p->public_state === 'ended';
                $buildId = ($recovery ? $p->recovery_id : null) ?? DB::table('game_releases')->where('id', $p->current_id)->value('build_id');
                $build = DB::table('game_builds as b')->join('game_products as g', 'g.id', '=', 'b.game_id')
                    ->where('b.id', $buildId)->whereNull('b.removal')->firstOrFail(['b.*', 'g.key']);
                if ($recovery && $p->recovery_id) {
                    DB::table('game_exposures')->upsert([['parent_id' => $id, 'build_id' => $buildId,
                        'last_use' => $at->toISOString()]], ['parent_id', 'build_id'], ['last_use']);
                }
                $bets = DB::table('game_details as d')->join('game_sets as s', 's.version_id', '=', 'd.version_id')
                    ->where('d.release_id', $p->current_id)->orderBy('d.sort_order')->orderBy('d.gacha_id')
                    ->get(['d.price_points', 'd.available', 's.ranks'])->map(fn ($d) => [
                        'betCoin' => $d->price_points, 'ranks' => self::ranks($d->ranks),
                        'available' => $d->available && $p->public_state === 'selling',
                    ]);
                foreach (V2GameProbe::modes($id, $user->id) as $probe) {
                    if ($probe->seed !== null) {
                        $out['seed'] = $probe->seed;
                    }
                }

                return $out + ['mode' => $recovery ? 'recovery' : 'sale', 'publicationRevisionId' => $p->current_id,
                    'gameVersion' => $build->version, 'gamePath' => $build->key.'/'.$build->version,
                    'interfaceVersions' => array_map('intval', explode(',', trim($build->interface_versions, '{}'))),
                    'publicState' => $p->public_state, 'stateVersion' => $p->state_version, 'bets' => $bets];
            });
        } catch (V2AuthenticationException $e) {
            throw $e;
        } catch (\Throwable) {
            throw new V2AuthenticationException('GAME_UNAVAILABLE', 503);
        }
    }

    private static function ranks(string $json): array
    {
        $items = [];
        foreach (json_decode($json, true, flags: JSON_THROW_ON_ERROR) as $threshold) {
            $items[] = ['no' => count($items) + 1, 'threshold' => (int) $threshold];
        }

        return $items;
    }

    private static function clock(): CarbonImmutable
    {
        return CarbonImmutable::parse(DB::scalar('SELECT clock_timestamp()'))->utc();
    }

    // The advisory lock covers absence. Only the owner of the full tuple can read the row.
    private function receipt(array $identity, ?string $hash, bool $invalidate): ?object
    {
        DB::statement("SET LOCAL lock_timeout = '3s'");
        DB::select('SELECT pg_advisory_xact_lock(12701,hashtext(?))', [json_encode($identity)]);
        $query = DB::table('game_spin_keys')->where($identity);
        $key = $query->lockForUpdate()->first();
        if ($key || (! $invalidate && ! $hash)) {
            return $key;
        }
        $at = self::clock();
        DB::table('game_spin_keys')->insert($identity + [
            'first_received_at' => $at->toISOString(), 'request_hash' => $hash,
            'state' => $invalidate ? 'invalid' : 'accepted', 'rejection' => $invalidate ? 'ROUND_NOT_FOUND' : null,
            'finalized_at' => $invalidate ? $at->toISOString() : null,
            'recovery_expires_at' => $at->addMinutes($invalidate ? 0 : 5)->addDays(30)->toISOString(),
        ]);

        return $query->lockForUpdate()->firstOrFail();
    }

    public function run(User $user, string $parent, string $op, array $input): array
    {
        $identity = ['user_id' => $user->id, 'parent_id' => $parent, 'spin_id' => $input['spinRequestId']];
        $hash = $op === 'spin' ? hash('sha256', json_encode(['betCoin' => $input['betCoin']])) : null;
        try {
            if ($hash) {
                DB::transaction(fn () => $this->receipt($identity, $hash, false));
            }
            $attempt = function (?string $token) use ($user, $parent, $op, $identity, $hash, $input) {
                return $this->transactions->run(function () use ($user, $parent, $op, $identity, $hash, $input, $token) {
                    $key = $this->receipt($identity, null, $op === 'status' && ! isset($input['roundId']));
                    if (isset($input['roundId']) && $key?->round_id !== $input['roundId']) {
                        DB::table('game_mismatches')->insert(['parent_id' => $parent, 'operation' => $op,
                            'fingerprint' => hash('sha256', json_encode([$identity, $input['roundId']]))]);

                        return self::error('RESULT_PENDING', $input);
                    }

                    return $this->resolve($user, $key, $op, $input, $hash, $token);
                });
            };
            $response = $attempt(null);
            if (isset($response['lease'])) {
                $response = $attempt($response['lease']);
            }
            if ($hash && isset(V2GameProbe::modes($parent, $user->id)['delay'])) {
                sleep(9);
            }

            return $response;
        } catch (\Throwable $failure) {
            // Do not forward query bindings, player credentials or request bodies to the logger.
            \Illuminate\Support\Facades\Log::warning('Game result unresolved', ['operation' => $op, 'type' => $failure::class]);
            // A failed commit cannot be interpreted as a rejection. Never retry an uncertain draw here.
            return self::error('RESULT_PENDING', $input);
        }
    }

    private function resolve(User $user, object $key, string $op, array $input, ?string $hash, ?string $token): array
    {
        $charge = $hash && $key->state === 'accepted';
        $detail = $state = null;
        if ($charge) {
            $parent = DB::table('game_parents')->where('id', $key->parent_id)->lockForUpdate()->firstOrFail();
            $detail = DB::table('game_details as d')->join('catalog_gachas as g', 'g.id', '=', 'd.gacha_id')
                ->where('d.release_id', $parent->current_id)->where('d.price_points', $input['betCoin'])
                ->where('d.available', true)->lockForUpdate()->first(['d.*', 'g.public_id as tier']);
            if ($detail) {
                $state = GachaDrawState::query()->where('gacha_id', $detail->gacha_id)
                    ->where('gacha_version_id', $detail->version_id)->where('probability_version_id', $detail->probability_id)
                    ->where('status', 'selling')->lockForUpdate()->first();
            }
        }
        $user = $this->member($user);
        $round = $prize = $recovery = null;
        if ($key->round_id) {
            $round = DB::table('game_rounds')->where('id', $key->round_id)->firstOrFail();
            $prize = DB::table('user_prizes')->where('user_id', $user->id)->where('id', $round->user_prize_id)
                ->lockForUpdate()->firstOrFail();
            $recovery = DB::table('game_recovery')->where('round_id', $round->id)->lockForUpdate()->first();
            DB::table('game_actions')->where('round_id', $round->id)->lockForUpdate()->get(['request_id']);
        }
        $at = self::clock();
        if ($at->gte($key->recovery_expires_at)) {
            return self::error('ROUND_EXPIRED', $input, $prize && $prize->status !== 'exchange_processing'
                ? ['roundId' => $round->id, 'prizeStatus' => $this->cards->status($prize)] : []);
        }
        if ($key->state === 'accepted') {
            $deadline = CarbonImmutable::parse($key->first_received_at)->utc()->addMinutes(5);
            if ($at->gte($deadline)) {
                $this->finalize($key, 'invalid', $deadline, 'ROUND_NOT_FOUND');

                return self::error('ROUND_NOT_FOUND', $input);
            }
            if (! $hash) {
                return self::error('RESULT_PENDING', $input);
            }
        }
        if ($key->state === 'invalid') {
            return self::error('ROUND_NOT_FOUND', $input);
        }
        if ($hash && $hash !== $key->request_hash) {
            return self::error('REQUEST_MISMATCH', $input, $round ? ['roundId' => $round->id] : []);
        }
        if ($key->state === 'refused') {
            return self::error($key->rejection, $input, $this->balance($user, $at, true));
        }
        if ($charge) {
            $modes = $detail ? V2GameProbe::modes($parent->id, $user->id, $detail->tier) : [];
            $reason = match (true) {
                ! $state, $parent->paused, $parent->ended, $at->lt($parent->publish_start_at),
                    $parent->publish_end_at && $at->gte($parent->publish_end_at) => 'BET_UNAVAILABLE',
                isset($modes['fixed']) && ! V2GameSelection::published($parent->current_id)
                    ->where('d.id', $detail->id)->where('p.public_id', $modes['fixed']->prize_id)->exists() => 'BET_UNAVAILABLE',
                isset($modes['sms_off']) || ! $this->sms->isVerified($user) => 'SMS_REQUIRED',
                ! $this->eligibility->eligibleForGame($user, $parent, $at) => 'NOT_ELIGIBLE',
                $this->points->wallet($user, $at)['total_points'] < $detail->price_points => 'INSUFFICIENT_BALANCE',
                default => null,
            };
            if ($reason) {
                $this->finalize($key, 'refused', $at, $reason);

                return self::error($reason, $input, $this->balance($user, $at, true));
            }
            $round = $this->draws->awardGame($user, $key, $detail, $state, $at, $modes['fixed'] ?? null, isset($modes['short_storage']));
            $this->finalize($key, 'won', $at, null, $round->id);
            DB::table('game_rounds')->insert((array) $round);
            DB::table('game_recovery')->insert(['round_id' => $round->id]);
            if (isset($modes['fixed'])) {
                DB::table('game_fixed_wins')->insert(['round_id' => $round->id, 'probe_id' => $modes['fixed']->id]);
            }
            if (isset($modes['fail_debit'])) {
                throw new \RuntimeException('Simulated debit rollback.');
            }
        }
        $data = DB::table('game_details as d')->join('game_releases as r', 'r.id', '=', 'd.release_id')
            ->join('game_builds as b', 'b.id', '=', 'r.build_id')->join('game_sets as s', 's.version_id', '=', 'd.version_id')
            ->where('d.id', $round->detail_id)->firstOrFail(['b.version', 's.ranks']);
        $base = ['roundId' => $round->id, 'spinRequestId' => $key->spin_id,
            'betCoin' => $round->bet, 'gameVersion' => $data->version, 'ranks' => self::ranks($data->ranks)];
        if ($op !== 'spin') {
            $response = $this->cards->respond($op, $user, $round, $prize, $recovery, $input, $at, $token);
            if ($response !== null) {
                return match ($response['outcome'] ?? null) {
                    'card_result' => $response + $base,
                    'card_action_ack' => $response + $this->balance($user, $at, true),
                    default => $response,
                };
            }
        }

        return $base + ['outcome' => 'spin_result', 'result' => ['winCoin' => $round->score,
            'rankIndex' => $round->rank_index, 'ranks' => $base['ranks']]] + $this->balance($user, $at);
    }

    private function finalize(object $key, string $state, CarbonImmutable $at, ?string $code, ?string $round = null): void
    {
        $changed = DB::table('game_spin_keys')->where('id', $key->id)->where('state', 'accepted')
            ->update(['state' => $state, 'finalized_at' => $at->toISOString(), 'rejection' => $code,
                'round_id' => $round, 'recovery_expires_at' => $at->addDays(30)->toISOString()]);
        if ($changed !== 1) {
            throw new \LogicException('Lost game acceptance.');
        }
    }
}
