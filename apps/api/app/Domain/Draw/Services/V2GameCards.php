<?php

namespace App\Domain\Draw\Services;

use App\Domain\Catalog\Services\V2GameProbe;
use App\Domain\Identity\Services\V2SmsVerificationService;
use App\Domain\PrizeShipping\Services\V2PrizeShippingService;
use App\Models\V2\User;
use Carbon\CarbonImmutable;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Str;

final class V2GameCards
{
    public function __construct(private V2PrizeShippingService $shipping, private V2SmsVerificationService $sms) {}

    public function status(object $prize): string
    {
        return match ($prize->status) {
            'stored' => 'held',
            'converted' => 'converted',
            'shipping_requested', 'packing', 'shipped', 'delivered' => 'shipping',
            'expired' => 'expired',
            default => 'other',
        };
    }

    private function card(object $prize, object $round): array
    {
        $origin = config('v2_identity.origins.user');
        $row = DB::table('catalog_gacha_version_prizes as v')
            ->leftJoin('catalog_gacha_version_prize_display as c', 'c.gacha_version_prize_id', '=', 'v.id')
            ->join('catalog_presentation_assets as a', 'a.id', '=', 'v.presentation_asset_id')
            ->where('v.id', $prize->gacha_version_prize_id)->where('a.is_public', true)
            ->where('a.media_type', 'image')->whereNull('a.archived_at')
            ->firstOrFail(['a.public_id', DB::raw('coalesce(c.display_name,v.display_name) as name')]);
        if (! is_string($origin) || ! preg_match('~\Ahttps://[a-zA-Z0-9.-]+(:\d+)?/?\z~', $origin)) {
            throw new \LogicException('Public image origin unavailable.');
        }

        return ['name' => $row->name, 'gradeLabel' => $round->grade_label,
            'imageUrl' => rtrim($origin, '/').'/api/v2/content/assets/'.$row->public_id];
    }

    private function internal(object $round, string $request): string
    {
        return hash('sha256', json_encode([$round->parent_id, $round->id, $request], JSON_THROW_ON_ERROR));
    }

    private function finish(object $receipt, CarbonImmutable $at, ?string $reason, ?string $exchange = null): void
    {
        $updated = DB::table('game_actions')->where(['round_id' => $receipt->round_id, 'request_id' => $receipt->request_id,
            'state' => 'pending', 'token' => $receipt->token])->update(['state' => $exchange ? 'done' : 'skipped',
                'token' => null, 'finalized_at' => $at->toISOString(), 'reason' => $reason, 'exchange_id' => $exchange]);
        if ($updated !== 1) {
            throw new \LogicException('Game exchange receipt lost.');
        }
    }

    // Only the matching game operation is proof of attribution. A conversion through
    // the prize screen (or the expiry job) leaves the in-game action unset.
    private function reconcile(User $user, object $round, object $prize, object $receipt, CarbonImmutable $at): void
    {
        $record = DB::table('idempotency_records')->where(['scope' => 'game.prize.exchange',
            'actor_type' => 'user', 'actor_public_id' => $user->public_id,
            'key_hash' => hash('sha256', $this->internal($round, $receipt->request_id))])->first();
        if (! $record) {
            $this->finish($receipt, $at, 'lease_expired');

            return;
        }
        $match = DB::table('prize_exchange_requests as x')
            ->join('prize_exchange_request_items as i', 'i.prize_exchange_request_id', '=', 'x.id')
            ->join('point_operations as p', 'p.id', '=', 'x.point_operation_id')
            ->join('point_ledger_entries as l', 'l.point_operation_id', '=', 'p.id')
            ->where('x.idempotency_record_id', $record->id)->where('x.public_id', $record->resource_public_id)
            ->where(['x.status' => 'completed', 'x.user_id' => $user->id, 'i.user_prize_id' => $prize->id,
                'p.user_id' => $user->id, 'l.user_id' => $user->id, 'p.source_type' => 'prize_exchange'])
            ->whereColumn('p.source_id', 'x.id')->sum('l.amount_delta');
        if ($record->status !== 'completed' || $prize->status !== 'converted' || (int) $match !== $round->score) {
            throw new \LogicException('Game exchange reconciliation pending.');
        }
        $this->finish($receipt, $at, null, $record->resource_public_id);
        DB::table('game_recovery')->where('round_id', $round->id)->update(['action' => 'convert', 'ended' => true]);
    }

    // Called in the transaction owning the spin, member, wallet, prize, recovery and action locks.
    public function respond(string $op, User $user, object $round, object $prize, object $state,
        array $input, CarbonImmutable $at, ?string $token): ?array
    {
        $ids = ['roundId' => $round->id, 'spinRequestId' => $input['spinRequestId']];
        $records = DB::table('game_actions')->where('round_id', $round->id);
        $recovery = DB::table('game_recovery')->where('round_id', $round->id);
        $previous = $op === 'action' ? (clone $records)->where('request_id', $input['requestId'])->first() : null;
        if ($previous && $previous->action !== $input['action']) {
            return V2GameRounds::error('REQUEST_MISMATCH', $ids);
        }
        if ($prize->status === 'exchange_processing') {
            return V2GameRounds::error('RESULT_PENDING', $ids);
        }
        $pending = (clone $records)->where('state', 'pending')->first();
        if ($pending && $at->gte($pending->lease_until)) {
            $this->reconcile($user, $round, $prize, $pending, $at);
            $state = $recovery->firstOrFail();
            $pending = null;
        }
        if ($pending && ($state->ended || $prize->status !== 'stored')) {
            // An external terminal change wins under the prize lock. Fence the old owner first.
            $this->finish($pending, $at, 'ended');
            $pending = null;
        }
        if ($pending && ($token !== $pending->token || $previous?->request_id !== $pending->request_id)) {
            return V2GameRounds::error('RESULT_PENDING', $ids);
        }
        if ($op === 'end' && ! $state->checked_at) {
            $recovery->update(['checked_at' => $at->toISOString(), 'multiplier' => $input['multiplier'],
                'win_coin' => $input['winCoin'], 'mismatch' => $input['winCoin'] !== $round->score]);
            $state = $recovery->firstOrFail();
        }
        $status = $this->status($prize);
        if (! $state->ended && ($status !== 'held' || $state->action !== null)) {
            $recovery->update(['ended' => true]);
            $state->ended = true;
        }
        $phase = $state->ended ? 'ended' : ($state->checked_at ? 'choosing' : 'playing');
        $allowed = $this->shipping->gamePrizeActions($prize, $at);
        $actions = ['convert' => $allowed['point_exchange']['allowed'], 'ship' => $allowed['shipping']['allowed']];
        $eligible = $phase === 'choosing' && ! $state->mismatch && $actions['convert'];
        $sms = $this->sms->isVerified($user) && ! isset(V2GameProbe::modes($round->parent_id, $user->id)['sms_off']);
        $current = ['prizeStatus' => $status, 'prizeActions' => $actions, 'convertAllowed' => $eligible && $sms];
        $ack = $ids + $current + ['outcome' => 'card_action_ack', 'action' => $state->action, 'roundPhase' => $phase];
        if ($op !== 'action') {
            return match ($phase) {
                'ended' => $ack,
                'playing' => null,
                'choosing' => $current + ['outcome' => 'card_result', 'action' => null, 'rankIndex' => $round->rank_index,
                    'scoreCoin' => $round->score, 'card' => $this->card($prize, $round)],
            };
        }

        $smsError = V2GameRounds::error('SMS_REQUIRED', $ids, $current);
        if ($previous && ! $pending) {
            return $phase === 'choosing' && $previous->reason === 'SMS_REQUIRED' && ! $sms ? $smsError : $ack;
        }
        if ($token && ! $pending) {
            return V2GameRounds::error('RESULT_PENDING', $ids);
        }
        $reason = match (true) {
            $phase !== 'choosing' => $phase,
            $input['action'] === 'keep' => null,
            ! $eligible => 'not_exchangeable',
            ! $sms => 'SMS_REQUIRED',
            default => null,
        };
        if ($pending) {
            if ($reason !== null) {
                $this->finish($pending, $at, $reason);

                return $reason === 'SMS_REQUIRED' ? $smsError : $ack;
            }

            return $this->exchange($user, $round, $prize, $pending, $at, $ids, $current);
        }

        $receipt = ['round_id' => $round->id, 'request_id' => $input['requestId'],
            'action' => $input['action'], 'accepted_at' => $at->toISOString()];
        if ($reason === null && $input['action'] === 'convert') {
            $lease = (string) Str::uuid7();
            DB::table('game_actions')->insert($receipt + ['state' => 'pending', 'token' => $lease,
                'lease_until' => $at->addSeconds(30)->toISOString()]);

            return isset(V2GameProbe::modes($round->parent_id, $user->id)['hold_exchange'])
                ? V2GameRounds::error('RESULT_PENDING', $ids) : compact('lease');
        }
        DB::table('game_actions')->insert($receipt + ['state' => $reason ? 'skipped' : 'done',
            'reason' => $reason, 'finalized_at' => $at->toISOString()]);
        if ($reason === null) {
            $recovery->update(['action' => 'keep', 'ended' => true]);

            return array_replace($ack, ['action' => 'keep', 'roundPhase' => 'ended', 'convertAllowed' => false]);
        }

        return $reason === 'SMS_REQUIRED' ? $smsError : $ack;
    }

    private function exchange(User $user, object $round, object $prize, object $receipt, CarbonImmutable $at,
        array $ids, array $current): array
    {
        try {
            DB::transaction(function () use ($user, $round, $prize, $receipt, $at) {
                $result = $this->shipping->exchangeGamePrize($user, $prize->public_id,
                    $this->internal($round, $receipt->request_id), (string) Str::uuid7(), $at);
                if (isset(V2GameProbe::modes($round->parent_id, $user->id)['fail_exchange'])) {
                    throw new \RuntimeException('Simulated exchange rollback.');
                }
                $this->finish($receipt, $at, null, $result['id']);
                DB::table('game_recovery')->where('round_id', $round->id)->update(['action' => 'convert', 'ended' => true]);
            });
        } catch (\Throwable $e) {
            // Only conclude failure inside the original locked transaction after savepoint rollback.
            if (! DB::connection()->getPdo()->inTransaction() || in_array((string) $e->getCode(), ['40001', '40P01'], true)
                || DB::table('user_prizes')->where('id', $prize->id)->value('status') !== 'stored') {
                throw $e;
            }
            $this->finish($receipt, $at, 'CONVERT_FAILED');

            return V2GameRounds::error('CONVERT_FAILED', $ids, $current);
        }

        return $ids + ['outcome' => 'card_action_ack', 'action' => 'convert', 'roundPhase' => 'ended',
            'prizeStatus' => 'converted', 'convertAllowed' => false, 'prizeActions' => ['convert' => false, 'ship' => false]];
    }
}
