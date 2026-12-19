<?php

namespace App\Domain\PrizeShipping\Services;

use App\Support\V2DatabaseTimestamp;
use App\Domain\Audit\V2\Services\V2AuditLogService;
use App\Domain\Outbox\Services\V2OutboxService;
use App\Domain\Mail\Services\V2TemplateMailDeliveryService;
use App\Domain\Point\Exceptions\V2PointException;
use App\Domain\Point\Services\V2PointIdempotencyService;
use App\Domain\Point\Services\V2PointService;
use App\Domain\PrizeShipping\Exceptions\V2PrizeShippingException;
use App\Models\V2\Admin;
use App\Models\V2\PrizeExchangeRequest;
use App\Models\V2\ShippingAddress;
use App\Models\V2\ShippingRequest;
use App\Models\V2\User;
use App\Models\V2\UserPhoneNumber;
use Carbon\CarbonImmutable;
use Illuminate\Database\QueryException;
use Illuminate\Support\Collection;
use Illuminate\Support\Facades\Crypt;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Str;
use Throwable;

final class V2PrizeShippingService
{
    private const USER_PRIZE_TRANSITIONS = [
        'stored' => ['exchange_processing', 'shipping_requested', 'hold', 'expired'],
        'exchange_processing' => ['converted', 'stored'],
        'shipping_requested' => ['packing', 'shipped', 'delivered', 'hold', 'stored'],
        'packing' => ['shipping_requested', 'shipped', 'delivered', 'hold', 'stored'],
        'shipped' => ['shipping_requested', 'packing', 'delivered', 'return_requested'],
        'delivered' => ['shipping_requested', 'packing', 'shipped'],
        'hold' => ['stored', 'shipping_requested', 'packing', 'return_requested'],
        'return_requested' => ['returned'],
    ];

    private const SHIPPING_TRANSITIONS = [
        'requested' => ['requested', 'packing', 'shipped', 'delivered', 'hold', 'canceled'],
        'packing' => ['requested', 'packing', 'shipped', 'delivered', 'hold', 'canceled'],
        'shipped' => ['requested', 'packing', 'shipped', 'delivered', 'return_requested'],
        'delivered' => ['requested', 'packing', 'shipped', 'delivered'],
        'hold' => ['requested', 'packing', 'return_requested'],
        'return_requested' => ['returned'],
    ];

    public function __construct(
        private readonly V2PointIdempotencyService $idempotency,
        private readonly V2PointService $points,
        private readonly V2AuditLogService $audit,
        private readonly V2OutboxService $outbox,
        private readonly V2TemplateMailDeliveryService $templateMail
    ) {
    }

    /** @return array{processed: int, failed: int} */
    public function autoExchangeExpired(int $limit = 1000): array
    {
        if ($limit < 1 || $limit > 1000) throw new \InvalidArgumentException('Limit must be between 1 and 1000.');
        $result = ['processed' => 0, 'failed' => 0];
        if (config('v2_prize_shipping.seven_day_auto_convert_enabled') !== true) return $result;
        $query = DB::table('user_prizes as p')->join('users as u', 'u.id', '=', 'p.user_id')
            ->whereIn('u.state', ['active', 'restricted'])->where('p.status', 'stored')->where('p.shipping_only_snapshot', false)
            ->whereNotExists(fn ($q) => $q->selectRaw('1')->from('account_closures as c')->whereColumn('c.user_id', 'u.id'))
            ->whereNotIn('p.id', $this->activePaymentHoldQuery())
            ->where('p.storage_expires_at', '<=', V2DatabaseTimestamp::format(now()->startOfSecond()))
            ->orderBy('p.id');
        $cursorKey = 'v2:prizes:auto-exchange:cursor';
        $cursor = (int) \Illuminate\Support\Facades\Cache::get($cursorKey, 0);
        $candidates = (clone $query)->where('p.id', '>', $cursor)->limit($limit)->get(['p.id', 'p.user_id']);
        if ($candidates->isEmpty() && $cursor > 0) {
            $candidates = $query->limit($limit)->get(['p.id', 'p.user_id']);
        }
        foreach ($candidates as $candidate) {
            try {
                $result['processed'] += $this->transaction(function () use ($candidate): int {
                    $user = User::query()->whereKey($candidate->user_id)->lockForUpdate()->firstOrFail();
                    if (! in_array($user->getRawOriginal('state'), ['active', 'restricted'], true)
                        || DB::table('account_closures')->where('user_id', $user->id)->exists()) return 0;
                    // Prize writers serialize on the user; skip stale candidates before creating a wallet.
                    $current = DB::table('user_prizes')->where('id', $candidate->id)->firstOrFail();
                    if (! $this->autoExchangeEligible($current, CarbonImmutable::parse(now())->startOfSecond(), true)) return 0;
                    $this->assertNoActiveHold([(int) $current->id]);
                    $this->points->initializeWallet($user->id);
                    $prize = DB::table('user_prizes')->where('id', $candidate->id)->lockForUpdate()->firstOrFail();
                    $now = CarbonImmutable::parse(now())->startOfSecond();
                    if (! $this->autoExchangeEligible($prize, $now, true)) return 0;
                    $this->assertNoActiveHold([(int) $prize->id]);
                    $requestId = (string) Str::uuid();
                    if ((int) $prize->exchange_point_snapshot === 0) {
                        $this->changePrizeStatus($prize, 'expired', 'system', null, null,
                            'zero_value_storage_expired', $requestId, $now, ['terminal_at' => $now]);
                        $this->audit->record('prize.zero_value_expired', [
                            'actor_type' => 'system', 'auth_realm' => 'system', 'request_id' => $requestId,
                            'target_type' => 'user_prize', 'target_public_id' => $prize->public_id,
                            'before' => ['status' => 'stored'], 'after' => ['status' => 'expired'],
                        ]);
                    } else {
                        $this->exchangePrizes($user, [$prize->public_id],
                            'auto-exchange:'.$prize->public_id, $requestId, true);
                    }
                    return 1;
                });
            } catch (Throwable $exception) {
                // Owning transaction rolled back. Preserve the candidate for retry.
                $result['failed']++;
                \Illuminate\Support\Facades\Log::warning('prize.auto_exchange_failed', [
                    'exception_type' => $exception::class,
                    'phase' => 'candidate_transaction',
                    'retryable' => true,
                ]);
            } finally {
                // Rotate bounded batches so one failing candidate cannot starve later IDs.
                // Cache is only a fairness hint; DB locks and constraints own correctness.
                \Illuminate\Support\Facades\Cache::put($cursorKey, (int) $candidate->id, 86400);
            }
        }
        return $result;
    }

    private function autoExchangeEligible(object $prize, CarbonImmutable $now, bool $allowZero = false): bool
    {
        return $prize->status === 'stored' && ! $prize->shipping_only_snapshot
            && CarbonImmutable::parse($prize->storage_expires_at)->lessThanOrEqualTo($now)
            && (int) $prize->exchange_point_snapshot >= ($allowZero ? 0 : 1);
    }

    public function expireShippingOnly(int $limit = 1000): int
    {
        if ($limit < 1 || $limit > 1000) {
            throw new \InvalidArgumentException('Expiration limit must be between 1 and 1000.');
        }
        $candidates = DB::table('user_prizes')
            ->where('shipping_only_snapshot', true)
            ->where('status', 'stored')
            ->where('storage_expires_at', '<=', V2DatabaseTimestamp::format(now()->startOfSecond()))
            ->whereNotIn('id', $this->activePaymentHoldQuery())
            ->orderBy('storage_expires_at')
            ->orderBy('id')
            ->limit($limit)
            ->get(['id', 'user_id']);
        $expired = 0;
        foreach ($candidates as $candidate) {
            $expired += $this->transaction(function () use ($candidate): int {
                DB::table('users')->where('id', $candidate->user_id)->lockForUpdate()->firstOrFail();
                DB::table('wallets')->where('user_id', $candidate->user_id)->lockForUpdate()->firstOrFail();
                $prize = DB::table('user_prizes')->where('id', $candidate->id)->lockForUpdate()->firstOrFail();
                $occurredAt = CarbonImmutable::parse(now())->startOfSecond();
                if (! $prize->shipping_only_snapshot
                    || $prize->status !== 'stored'
                    || CarbonImmutable::parse($prize->storage_expires_at)->greaterThan($occurredAt)
                    || DB::query()->fromSub($this->activePaymentHoldQuery(), 'active_payment_hold')
                        ->where('user_prize_id', $prize->id)->exists()) {
                    return 0;
                }
                $requestId = (string) Str::uuid();
                $this->changePrizeStatus(
                    $prize,
                    'expired',
                    'system',
                    null,
                    null,
                    'shipping_only_storage_expired',
                    $requestId,
                    $occurredAt,
                    ['terminal_at' => $occurredAt]
                );
                $this->audit->record('prize.shipping_only_expired', [
                    'actor_type' => 'system',
                    'auth_realm' => 'system',
                    'request_id' => $requestId,
                    'target_type' => 'user_prize',
                    'target_public_id' => $prize->public_id,
                    'reason_code' => 'shipping_only_storage_expired',
                    'occurred_at' => $occurredAt,
                    'before' => ['status' => 'stored'],
                    'after' => ['status' => 'expired'],
                ]);

                return 1;
            });
        }

        return $expired;
    }

    /** @return array<string, mixed> */
    public function prizes(User $user, ?string $cursor, int $limit, ?string $statusGroup = null): array
    {
        if (! in_array($statusGroup, [null, 'stored', 'shipping'], true)) {
            throw new V2PrizeShippingException('INVALID_PAGINATION', 422, 'The status group is invalid.');
        }
        $limit = $this->limit($limit);
        $after = $this->decodeCursor($cursor, $statusGroup);
        $rows = $this->prizeQuery($user->id)
            ->when($statusGroup !== null, function ($query) use ($statusGroup): void {
                $query->where(function ($states) use ($statusGroup): void {
                    $states->whereIn('up.status', $statusGroup === 'stored' ? ['stored'] : ['shipping_requested', 'packing', 'shipped', 'delivered', 'return_requested'])
                        ->orWhere(function ($hold) use ($statusGroup): void {
                            $hold->where('up.status', 'hold');
                            $linked = fn ($items) => $items->selectRaw('1')->from('shipping_request_items as item')->whereColumn('item.user_prize_id', 'up.id');
                            $statusGroup === 'shipping' ? $hold->whereExists($linked) : $hold->whereNotExists($linked);
                        });
                });
            })
            ->when($after !== null, fn ($query) => $query->where('up.id', '<', $after))
            ->orderByDesc('up.id')
            ->limit($limit + 1)
            ->get();
        $hasMore = $rows->count() > $limit;
        $now = CarbonImmutable::parse(now())->startOfSecond();
        $items = $rows->take($limit)
            ->map(fn (object $row): array => $this->prize($row, $now))
            ->all();

        return [
            'items' => $items,
            'next_cursor' => $hasMore && $items !== []
                ? $this->encodeCursor((int) $rows->get($limit - 1)->id, $statusGroup)
                : null,
        ];
    }

    /** @return array<string, mixed> */
    public function prizeDetail(User $user, string $publicId): array
    {
        $row = $this->prizeQuery($user->id)->where('up.public_id', $publicId)->first();
        if ($row === null) {
            throw $this->notFound('USER_PRIZE_NOT_FOUND');
        }
        $history = DB::table('user_prize_status_histories')
            ->where('user_prize_id', $row->id)
            ->orderBy('id')
            ->get(['from_status', 'to_status', 'reason_code', 'occurred_at'])
            ->map(static fn (object $item): array => [
                'from_status' => $item->from_status,
                'to_status' => $item->to_status,
                'reason_code' => $item->reason_code,
                'occurred_at' => CarbonImmutable::parse($item->occurred_at)->toIso8601String(),
            ])->all();

        return [
            ...$this->prize($row, CarbonImmutable::parse(now())->startOfSecond()),
            'status_history' => $history,
        ];
    }

    /**
     * @param list<string> $publicIds
     * @return array<string, mixed>
     */
    public function exchange(
        User $user,
        array $publicIds,
        string $idempotencyKey,
        string $requestId
    ): array {
        return $this->exchangePrizes($user, $publicIds, $idempotencyKey, $requestId, false);
    }

    /** @return array<string, mixed> */
    public function exchangeGamePrize(User $user, string $prize, string $key, string $requestId, CarbonImmutable $decision): array
    {
        if (DB::transactionLevel() < 1) {
            throw new \LogicException('Game exchange requires the owning transaction.');
        }

        return $this->exchangePrizes($user, [$prize], $key, $requestId, false, $decision);
    }

    public function gamePrizeActions(object $prize, CarbonImmutable $at): array
    {
        return $this->prizeAllowedActions($prize, $at, $this->activePaymentHoldQuery()
            ->where('user_prize_id', $prize->id)->exists());
    }

    /** @param list<string> $publicIds @return array<string, mixed> */
    private function exchangePrizes(User $user, array $publicIds, string $idempotencyKey, string $requestId, bool $system, ?CarbonImmutable $decision = null): array
    {
        if (! $system) $this->assertSmsVerified($user);
        $ids = $this->publicIds($publicIds);
        $this->idempotencyKey($idempotencyKey);

        return $this->transactionWithHoldAudit(
            function () use ($user, $ids, $idempotencyKey, $requestId, $system, $decision): array {
            $scope = $decision ? 'game.prize.exchange' : ($system ? 'prize.auto_exchange' : 'prize.exchange');
            $claim = $this->claim($scope, $user, $idempotencyKey, ['prize_ids' => $ids]);
            if ($claim->replay) {
                $request = PrizeExchangeRequest::query()
                    ->where('public_id', $claim->record->resource_public_id)
                    ->firstOrFail();
                $response = $request->response_data;
                $response['idempotent_replay'] = true;
                $this->audit->record('prize.exchange_replayed', $this->auditAttributes(
                    $user,
                    'prize_exchange_request',
                    $request->public_id,
                    $requestId
                ));

                return $response;
            }

            DB::table('users')->where('id', $user->id)->lockForUpdate()->first();
            if (! $system) $this->assertSmsVerified($user);
            DB::table('wallets')->where('user_id', $user->id)->lockForUpdate()->first();
            $prizes = DB::table('user_prizes')
                ->where('user_id', $user->id)
                ->whereIn('public_id', $ids)
                ->orderBy('id')
                ->lockForUpdate()
                ->get();
            if ($prizes->count() !== count($ids)) {
                throw $this->notFound('USER_PRIZE_NOT_FOUND');
            }
            $this->assertNoActiveHold($prizes->pluck('id')->map(fn ($id): int => (int) $id)->all());
            $now = $decision ?? CarbonImmutable::parse(now())->startOfSecond();
            foreach ($prizes as $prize) {
                if ($system ? ! $this->autoExchangeEligible($prize, $now) : ! $this->prizeAllowedActions($prize, $now, false)['point_exchange']['allowed']) {
                    throw new V2PrizeShippingException(
                        'PRIZE_NOT_EXCHANGEABLE',
                        409,
                        'One or more Prizes cannot be exchanged.'
                    );
                }
            }

            $total = (int) $prizes->sum('exchange_point_snapshot');
            $request = new PrizeExchangeRequest();
            $request->forceFill([
                'user_id' => $user->id,
                'idempotency_record_id' => $claim->record->id,
                'request_hash' => $claim->record->request_hash,
                'status' => 'processing',
                'requested_count' => count($ids),
                'exchange_point_total' => 0,
                'created_at' => $now,
            ])->save();

            foreach ($prizes as $prize) {
                $this->changePrizeStatus(
                    $prize,
                    'exchange_processing',
                    $system ? 'system' : 'user',
                    $system ? null : $user->public_id,
                    null,
                    'exchange_requested',
                    $requestId,
                    $now
                );
                DB::table('prize_exchange_request_items')->insert([
                    'prize_exchange_request_id' => $request->id,
                    'user_prize_id' => $prize->id,
                    'exchange_point_snapshot' => $prize->exchange_point_snapshot,
                    'created_at' => V2DatabaseTimestamp::format($now),
                ]);
            }
            $point = $this->points->grantPrizeExchange(
                $user->id,
                $request->id,
                $request->public_id,
                $total,
                $now,
                $system
            );
            foreach ($prizes as $prize) {
                $prize->status = 'exchange_processing';
                $this->changePrizeStatus(
                    $prize,
                    'converted',
                    $system ? 'system' : 'user',
                    $system ? null : $user->public_id,
                    null,
                    'exchange_completed',
                    $requestId,
                    $now,
                    ['exchanged_point_amount' => $prize->exchange_point_snapshot, 'terminal_at' => $now]
                );
            }

            $response = [
                'id' => $request->public_id,
                'status' => 'completed',
                'exchanged_count' => count($ids),
                'exchange_point_total' => $total,
                'wallet_free_points_after' => $point['wallet_free_after'],
                'idempotent_replay' => false,
            ];
            DB::table('prize_exchange_requests')->where('id', $request->id)->update([
                'status' => 'completed',
                'exchange_point_total' => $total,
                'point_operation_id' => $point['operation']->id,
                'response_data' => json_encode($response, JSON_THROW_ON_ERROR),
                'completed_at' => V2DatabaseTimestamp::format($now),
            ]);
            $this->idempotency->complete(
                $claim->record,
                'prize_exchange_request',
                $request->public_id,
                $response
            );
            $this->audit->record($system ? 'prize.auto_exchanged' : 'prize.exchanged', array_replace($this->auditAttributes(
                $user,
                'prize_exchange_request',
                $request->public_id,
                $requestId,
                ['prize_count' => count($ids), 'point_total' => $total]
            ), $system ? ['actor_type' => 'system', 'actor_public_id' => null, 'auth_realm' => 'system'] : []));
            $this->outbox->enqueue(
                'prize.exchange',
                'prize_exchange_request',
                $request->public_id,
                'prize.exchange.completed',
                ['prize_count' => count($ids), 'point_total' => $total],
                'prize.exchange.completed:'.$request->public_id
            );

                return $response;
            },
            $user,
            'prize.exchange_rejected_hold',
            'prize_selection',
            $ids,
            $requestId
        );
    }

    /** @return array<string, mixed> */
    public function addresses(User $user): array
    {
        $this->assertSmsVerified($user);
        $items = ShippingAddress::query()
            ->where('user_id', $user->id)
            ->orderByDesc('id')
            ->get()
            ->map(fn (ShippingAddress $address): array => $this->address($address, false))
            ->all();

        return ['items' => $items];
    }

    /** @return array<string, mixed> */
    public function addressDetail(User $user, string $publicId, string $requestId): array
    {
        $this->assertSmsVerified($user);
        $address = $this->ownedAddress($user, $publicId);
        $this->audit->record('shipping.address_read', $this->auditAttributes(
            $user,
            'shipping_address',
            $address->public_id,
            $requestId
        ));

        return $this->address($address, true);
    }

    /** @param array<string, string|null> $input @return array<string, mixed> */
    public function createAddress(
        User $user,
        array $input,
        string $requestId
    ): array
    {
        $this->assertSmsVerified($user);
        $plain = $this->validatedAddress($input);

        return $this->transaction(
            fn (): array => $this->persistAddress($user, $plain, $requestId)
        );
    }

    /**
     * @param array<string, string|null> $input
     * @return array{data: array<string, mixed>, idempotent_replay: bool}
     */
    public function createAddressIdempotent(
        User $user,
        array $input,
        string $idempotencyKey,
        string $requestId
    ): array {
        $this->assertSmsVerified($user);
        $plain = $this->validatedAddress($input);
        $this->idempotencyKey($idempotencyKey);

        return $this->transaction(function () use (
            $user,
            $plain,
            $idempotencyKey,
            $requestId
        ): array {
            $claim = $this->claim(
                'shipping.address.create',
                $user,
                $idempotencyKey,
                $plain
            );
            if ($claim->replay) {
                $this->assertSmsVerified($user, true);
                $address = ShippingAddress::query()
                    ->where('user_id', $user->id)
                    ->where('public_id', $claim->record->resource_public_id)
                    ->first();
                if (! $address instanceof ShippingAddress) {
                    throw new V2PrizeShippingException(
                        'IDEMPOTENCY_FAILURE',
                        409,
                        'The original Address response is no longer available.'
                    );
                }

                return [
                    'data' => $this->address($address, true),
                    'idempotent_replay' => true,
                ];
            }
            $response = $this->persistAddress($user, $plain, $requestId);
            $this->idempotency->complete(
                $claim->record,
                'shipping_address',
                $response['id']
            );

            return [
                'data' => $response,
                'idempotent_replay' => false,
            ];
        });
    }

    /**
     * @param array<string, string> $plain
     * @return array<string, mixed>
     */
    private function persistAddress(User $user, array $plain, string $requestId): array
    {
        $this->assertSmsVerified($user, true);
        $address = new ShippingAddress();
        $address->forceFill([
            'user_id' => $user->id,
            ...$this->encryptedAddress($plain),
        ])->save();
        $this->audit->record('shipping.address_created', $this->auditAttributes(
            $user,
            'shipping_address',
            $address->public_id,
            $requestId
        ));

        return $this->address($address, true);
    }

    /** @param array<string, string|null> $input @return array<string, mixed> */
    public function updateAddress(
        User $user,
        string $publicId,
        array $input,
        string $requestId
    ): array {
        $this->assertSmsVerified($user);
        $plain = $this->validatedAddress($input);

        return $this->transaction(function () use (
            $user,
            $publicId,
            $plain,
            $requestId
        ): array {
            $this->assertSmsVerified($user, true);
            $address = $this->ownedAddress($user, $publicId);
            $address->forceFill($this->encryptedAddress($plain))->save();
            $this->audit->record('shipping.address_updated', $this->auditAttributes(
                $user,
                'shipping_address',
                $address->public_id,
                $requestId
            ));

            return $this->address($address->refresh(), true);
        });
    }

    public function deleteAddress(User $user, string $publicId, string $requestId): void
    {
        $this->assertSmsVerified($user);
        $this->transaction(function () use ($user, $publicId, $requestId): void {
            $this->assertSmsVerified($user, true);
            $address = $this->ownedAddress($user, $publicId);
            $address->delete();
            $this->audit->record('shipping.address_deleted', $this->auditAttributes(
                $user,
                'shipping_address',
                $address->public_id,
                $requestId
            ));
        });
    }

    /**
     * @param list<string> $prizeIds
     * @return array<string, mixed>
     */
    public function shippingPolicy(User $user): array
    {
        $this->assertSmsVerified($user);

        return app(V2ShippingMinimumPointService::class)->policy();
    }

    public function createShippingRequest(
        User $user,
        string $addressId,
        array $prizeIds,
        string $idempotencyKey,
        string $requestId
    ): array {
        $this->assertSmsVerified($user);
        $ids = $this->publicIds($prizeIds);
        $this->idempotencyKey($idempotencyKey);

        return $this->transactionWithHoldAudit(
            function () use ($user, $addressId, $ids, $idempotencyKey, $requestId): array {
            $claim = $this->claim('shipping.request', $user, $idempotencyKey, [
                'address_id' => $addressId,
                'prize_ids' => $ids,
            ]);
            if ($claim->replay) {
                $request = ShippingRequest::query()
                    ->where('public_id', $claim->record->resource_public_id)
                    ->firstOrFail();
                $response = $request->response_data;
                $response['idempotent_replay'] = true;

                return $response;
            }

            DB::table('users')->where('id', $user->id)->lockForUpdate()->first();
            $this->assertSmsVerified($user);
            DB::table('wallets')->where('user_id', $user->id)->lockForUpdate()->first();
            $prizes = DB::table('user_prizes')
                ->where('user_id', $user->id)
                ->whereIn('public_id', $ids)
                ->orderBy('id')
                ->lockForUpdate()
                ->get();
            if ($prizes->count() !== count($ids)) {
                throw $this->notFound('USER_PRIZE_NOT_FOUND');
            }
            $this->assertNoActiveHold($prizes->pluck('id')->map(fn ($id): int => (int) $id)->all());
            $now = CarbonImmutable::parse(now())->startOfSecond();
            foreach ($prizes as $prize) {
                if (! $this->prizeAllowedActions($prize, $now, false)['shipping']['allowed']) {
                    throw new V2PrizeShippingException(
                        'PRIZE_NOT_SHIPPABLE',
                        409,
                        'One or more Prizes cannot be shipped.'
                    );
                }
            }
            $snapshot = app(V2ShippingMinimumPointService::class)->shippingSnapshot($prizes);
            $address = $this->ownedAddress($user, $addressId);
            $plain = $this->decryptedAddress($address);
            $shipping = new ShippingRequest();
            $shipping->forceFill([
                'user_id' => $user->id,
                'shipping_address_id' => $address->id,
                'idempotency_record_id' => $claim->record->id,
                'request_hash' => $claim->record->request_hash,
                'status' => 'requested',
                ...$this->encryptedAddress($plain, snapshot: true),
                'requested_at' => $now,
                ...$snapshot,
            ])->save();
            foreach ($prizes as $prize) {
                $this->changePrizeStatus(
                    $prize,
                    'shipping_requested',
                    'user',
                    $user->public_id,
                    null,
                    'shipping_requested',
                    $requestId,
                    $now
                );
                DB::table('shipping_request_items')->insert([
                    'shipping_request_id' => $shipping->id,
                    'user_prize_id' => $prize->id,
                    'created_at' => V2DatabaseTimestamp::format($now),
                ]);
            }
            $this->shippingHistory(
                $shipping,
                null,
                'requested',
                'user',
                $user->public_id,
                null,
                'shipping_requested',
                $requestId,
                $now
            );
            $response = [
                'id' => $shipping->public_id,
                'status' => 'requested',
                'prize_count' => count($ids),
                'requested_at' => $now->toIso8601String(),
                'idempotent_replay' => false,
            ];
            DB::table('shipping_requests')->where('id', $shipping->id)->update([
                'response_data' => json_encode($response, JSON_THROW_ON_ERROR),
            ]);
            $this->idempotency->complete(
                $claim->record,
                'shipping_request',
                $shipping->public_id,
                $response
            );
            $this->audit->record('shipping.request_created', $this->auditAttributes(
                $user,
                'shipping_request',
                $shipping->public_id,
                $requestId,
                ['prize_count' => count($ids)]
            ));
            $this->outbox->enqueue(
                'shipping.request',
                'shipping_request',
                $shipping->public_id,
                'shipping.request.created',
                ['prize_count' => count($ids)],
                'shipping.request.created:'.$shipping->public_id
            );
            $this->templateMail->schedule(
                'shipping_requested',
                'shipping.requested:'.$shipping->public_id,
                'shipping_request',
                $shipping->public_id
            );

                return $response;
            },
            $user,
            'shipping.request_rejected_hold',
            'prize_selection',
            $ids,
            $requestId
        );
    }

    /** @return array<string, mixed> */
    public function shippingRequests(User $user, ?string $cursor, int $limit): array
    {
        return $this->shippingPage(
            DB::table('shipping_requests')->where('user_id', $user->id),
            $cursor,
            $limit,
            false
        );
    }

    /** @return array<string, mixed> */
    public function shippingDetail(User $user, string $publicId, string $requestId): array
    {
        $request = ShippingRequest::query()
            ->where('user_id', $user->id)
            ->where('public_id', $publicId)
            ->first();
        if ($request === null) {
            throw $this->notFound('SHIPPING_REQUEST_NOT_FOUND');
        }
        $this->audit->record('shipping.request_address_read', $this->auditAttributes(
            $user,
            'shipping_request',
            $request->public_id,
            $requestId
        ));

        return $this->shipping($request, true, false);
    }

    /** @return array<string, mixed> */
    public function adminShippingRequests(
        ?string $cursor,
        int $limit,
        mixed $status = 'requested',
        mixed $dateFrom = null,
        mixed $dateTo = null
    ): array
    {
        [$status, $from, $to] = $this->shippingFilters($status, $dateFrom, $dateTo);
        $query = DB::table('shipping_requests')
            ->join('users', 'users.id', '=', 'shipping_requests.user_id')
            ->select(['shipping_requests.*', 'users.public_id as user_public_id']);
        if ($status !== 'all') {
            $query->where('shipping_requests.status', $status);
        }
        if ($from !== null) {
            $query->where('shipping_requests.created_at', '>=', $from->utc()->toIso8601String());
        }
        if ($to !== null) {
            $query->where('shipping_requests.created_at', '<', $to->addDay()->utc()->toIso8601String());
        }

        return $this->shippingPage($query, $cursor, $limit, true);
    }

    /** @return array<string, mixed> */
    public function adminShippingDetail(Admin $admin, string $publicId, string $requestId): array
    {
        $request = ShippingRequest::query()->where('public_id', $publicId)->first();
        if ($request === null) {
            throw $this->notFound('SHIPPING_REQUEST_NOT_FOUND');
        }
        $this->audit->record('shipping.admin_address_read', $this->auditAttributes(
            $admin,
            'shipping_request',
            $request->public_id,
            $requestId,
            permission: 'shipping.request.manage'
        ));

        return $this->shipping($request, true, true);
    }

    /** @return array<string, mixed> */
    public function transitionShipping(
        Admin $admin,
        string $publicId,
        string $toStatus,
        ?string $carrierCode,
        ?string $trackingNumber,
        ?string $reason,
        string $requestId
    ): array {
        $carrierCode = $this->optionalShippingValue($carrierCode, 64);
        $trackingNumber = $this->optionalShippingValue($trackingNumber, 191);
        $reason = $this->optionalShippingValue($reason, 191);

        return $this->transaction(function () use (
            $admin,
            $publicId,
            $toStatus,
            $carrierCode,
            $trackingNumber,
            $reason,
            $requestId
        ): array {
            $ownerId = ShippingRequest::query()->where('public_id', $publicId)->value('user_id');
            if ($ownerId === null) throw $this->notFound('SHIPPING_REQUEST_NOT_FOUND');
            DB::table('users')->where('id', $ownerId)->lockForUpdate()->firstOrFail();
            $shipping = ShippingRequest::query()
                ->where('public_id', $publicId)
                ->lockForUpdate()
                ->first();
            if ($shipping === null) {
                throw $this->notFound('SHIPPING_REQUEST_NOT_FOUND');
            }
            $from = $shipping->status;
            if (! in_array($toStatus, self::SHIPPING_TRANSITIONS[$from] ?? [], true)) {
                throw new V2PrizeShippingException(
                    'SHIPPING_TRANSITION_NOT_ALLOWED',
                    409,
                    'The Shipping transition is not allowed.'
                );
            }
            if (
                in_array($toStatus, ['shipped', 'delivered', 'returned'], true)
                && (
                    (! is_string($carrierCode) || trim($carrierCode) === '')
                        && ($shipping->carrier_code === null || $shipping->carrier_code === '')
                    || (! is_string($trackingNumber) || trim($trackingNumber) === '')
                        && $shipping->tracking_number_ciphertext === null
                )
            ) {
                throw new V2PrizeShippingException(
                    'TRACKING_REQUIRED',
                    422,
                    'Carrier and Tracking Number are required.'
                );
            }
            $now = CarbonImmutable::parse(now())->startOfSecond();
            $previouslyShipped = $from === 'shipped'
                || DB::table('shipping_request_status_histories')
                    ->where('shipping_request_id', $shipping->id)
                    ->where('to_status', 'shipped')
                    ->exists();
            $items = DB::table('shipping_request_items as item')
                ->join('user_prizes as prize', 'prize.id', '=', 'item.user_prize_id')
                ->where('item.shipping_request_id', $shipping->id)
                ->orderBy('prize.id')
                ->lockForUpdate()
                ->get(['prize.*']);
            $targetPrizeStatus = $this->prizeStatusForShipping($toStatus);
            if ($toStatus === 'canceled' && DB::table('account_closures')->where('user_id', $shipping->user_id)->exists()) {
                $targetPrizeStatus = 'forfeited';
            }
            foreach ($items as $prize) {
                if ($prize->status === $targetPrizeStatus) {
                    continue;
                }
                $this->changePrizeStatus(
                    $prize,
                    $targetPrizeStatus,
                    'admin',
                    $admin->public_id,
                    $admin->role->value,
                    $reason ?: 'shipping_status_updated',
                    $requestId,
                    $now,
                    ['terminal_at' => in_array(
                        $targetPrizeStatus,
                        ['delivered', 'returned', 'canceled', 'forfeited'],
                        true
                    ) ? $now : null]
                );
            }
            $trackingCiphertext = $trackingNumber === null
                ? $shipping->tracking_number_ciphertext
                : Crypt::encryptString(trim($trackingNumber));
            $shipping->forceFill([
                'status' => $toStatus,
                'carrier_code' => $carrierCode === null ? $shipping->carrier_code : trim($carrierCode),
                'tracking_number_ciphertext' => $trackingCiphertext,
                'shipped_at' => in_array($toStatus, ['shipped', 'delivered'], true)
                    && $shipping->shipped_at === null
                        ? $now
                        : $shipping->shipped_at,
                'terminal_at' => in_array($toStatus, ['delivered', 'returned', 'canceled'], true)
                    ? $now
                    : null,
            ])->save();
            $this->shippingHistory(
                $shipping,
                $from,
                $toStatus,
                'admin',
                $admin->public_id,
                $admin->role->value,
                $reason ?: 'shipping_status_updated',
                $requestId,
                $now,
                $trackingNumber
            );
            $this->audit->record('shipping.status_changed', $this->auditAttributes(
                $admin,
                'shipping_request',
                $shipping->public_id,
                $requestId,
                ['from_status' => $from, 'to_status' => $toStatus],
                'shipping.request.manage'
            ));
            $this->outbox->enqueue(
                'shipping.status',
                'shipping_request',
                $shipping->public_id,
                'shipping.status.changed',
                ['from_status' => $from, 'to_status' => $toStatus],
                'shipping.status.changed:'.$shipping->public_id.':'.$requestId
            );
            if ($toStatus === 'shipped' && ! $previouslyShipped) {
                $this->templateMail->schedule(
                    'shipping_completed',
                    'shipping.completed:'.$shipping->public_id,
                    'shipping_request',
                    $shipping->public_id
                );
            }

            return $this->shipping($shipping->refresh(), true, true);
        });
    }

    /**
     * @param array<mixed> $publicIds
     * @return list<array<string, string>>
     */
    public function adminShippingCsvRows(
        Admin $admin,
        array $publicIds,
        string $requestId
    ): array {
        $requests = $this->selectedShippingRequests($publicIds);

        $itemGroups = $this->adminShippingItems(
            $requests->pluck('id')->map(fn ($id): int => (int) $id)->all()
        );
        $rows = $requests->map(function (object $shipping) use ($itemGroups): array {
            $address = $this->decryptedAddress($shipping);
            $items = $itemGroups->get((int) $shipping->id, collect());

            return [
                '氏名' => (string) $address['recipient_name'],
                '郵便番号' => (string) $address['postal_code'],
                '住所' => implode('', array_filter([
                    (string) $address['prefecture'],
                    (string) $address['city'],
                    (string) $address['street'],
                    $address['building'] === null ? '' : ' '.(string) $address['building'],
                ], static fn (string $part): bool => $part !== '')),
                '電話番号' => (string) $address['phone_number'],
                '商品名' => $items->pluck('name')->implode(' / '),
                'ユーザーID（Public ID）' => (string) $shipping->user_public_id,
                '配送ID' => (string) $shipping->public_id,
                '商品ID' => $items->pluck('product_id')->implode(' / '),
                '状態' => $this->shippingStatusLabel((string) $shipping->status),
            ];
        })->values()->all();

        $this->audit->record('shipping.csv_exported', $this->auditAttributes(
            $admin,
            'shipping_request_selection',
            null,
            $requestId,
            ['row_count' => count($rows)],
            'shipping.request.manage'
        ));

        return $rows;
    }

    /** @param array<mixed> $publicIds */
    private function selectedShippingRequests(array $publicIds): \Illuminate\Support\Collection
    {
        $ids = [];
        foreach ($publicIds as $publicId) {
            if (! is_string($publicId) || ! Str::isUuid($publicId)) {
                throw $this->invalidShippingQuery();
            }
            $ids[$publicId] = true;
        }
        $ids = array_keys($ids);
        if ($ids === [] || count($ids) > 500) {
            throw $this->invalidShippingQuery();
        }

        $requests = DB::table('shipping_requests as shipping')
            ->join('users as user', 'user.id', '=', 'shipping.user_id')
            ->whereIn('shipping.public_id', $ids)
            ->orderBy('shipping.id')
            ->get([
                'shipping.*',
                'user.public_id as user_public_id',
            ]);
        if ($requests->count() !== count($ids)) {
            throw $this->notFound('SHIPPING_REQUEST_NOT_FOUND');
        }

        return $requests;
    }

    /**
     * @param array<mixed> $publicIds
     * @return array{csv: string, filename: string, warning_count: int, warnings: list<array{shipping_id: string, codes: list<string>}>}
     */
    public function adminB2ShippingExport(Admin $admin, array $publicIds, string $requestId): array
    {
        $requests = $this->selectedShippingRequests($publicIds);
        $writer = app(V2B2ShippingCsv::class);
        $settings = $writer->settings();
        $counts = DB::table('shipping_request_items')
            ->whereIn('shipping_request_id', $requests->pluck('id'))
            ->selectRaw('shipping_request_id, count(*) as item_count')
            ->groupBy('shipping_request_id')->pluck('item_count', 'shipping_request_id');
        $now = CarbonImmutable::now('Asia/Tokyo');
        $rows = [];
        $warnings = [];
        foreach ($requests as $shipping) {
            $result = $writer->row((string) $shipping->public_id, $this->decryptedAddress($shipping),
                (int) ($counts[$shipping->id] ?? 0), $settings, $now);
            $rows[] = $result['row'];
            if ($result['codes'] !== []) {
                $warnings[] = ['shipping_id' => (string) $shipping->public_id, 'codes' => $result['codes']];
            }
        }
        $csv = $writer->encode($rows);
        $this->audit->record('shipping.b2_csv_exported', $this->auditAttributes(
            $admin, 'shipping_request_selection', null, $requestId,
            ['shipping_count' => count($rows), 'warning_count' => count($warnings)],
            'shipping.request.manage'
        ));

        return ['csv' => $csv, 'filename' => 'b2cloud-shipping-'.$now->format('Ymd-Hi').'.csv',
            'warning_count' => count($warnings), 'warnings' => $warnings];
    }

    private function prizeQuery(int $userId): \Illuminate\Database\Query\Builder
    {
        return DB::table('user_prizes as up')
            ->join('draw_results as dr', 'dr.id', '=', 'up.draw_result_id')
            ->leftJoinSub(
                $this->activePaymentHoldQuery(),
                'active_payment_hold',
                'active_payment_hold.user_prize_id',
                '=',
                'up.id'
            )
            ->where('up.user_id', $userId)
            ->select([
                'up.id',
                'up.public_id',
                'up.status',
                'up.exchange_point_snapshot',
                'up.shipping_only_snapshot',
                'up.exchange_only_snapshot',
                'up.exchanged_point_amount',
                'up.acquired_at',
                'up.storage_expires_at',
                'up.terminal_at',
                'dr.public_id as draw_result_public_id',
                'dr.display_snapshot',
                'dr.display_snapshot_sha256',
                'active_payment_hold.user_prize_id as active_payment_hold_prize_id',
            ]);
    }

    /** @return array<string, mixed> */
    private function prize(object $row, CarbonImmutable $now): array
    {
        $snapshot = is_string($row->display_snapshot)
            ? json_decode($row->display_snapshot, true, flags: JSON_THROW_ON_ERROR)
            : (array) $row->display_snapshot;
        $prize = $snapshot['prize'] ?? null;
        $rank = $snapshot['rank'] ?? null;
        if (! is_array($prize) || ! is_array($rank)) {
            throw new V2PrizeShippingException(
                'USER_PRIZE_PRESENTATION_UNAVAILABLE',
                500,
                'The User Prize presentation is unavailable.'
            );
        }
        $actions = $this->prizeAllowedActions(
            $row,
            $now,
            $row->active_payment_hold_prize_id !== null
        );

        return [
            'id' => $row->public_id,
            'presentation' => [
                'prize_id' => $prize['id'],
                'name' => $prize['name'],
                'image' => $prize['presentation_asset'] ?? null,
                'rank' => [
                    'id' => $rank['id'],
                    'name' => $rank['name'],
                ],
            ],
            'status' => $row->status,
            'exchange_points' => (int) $row->exchange_point_snapshot,
            'shipping_only' => (bool) $row->shipping_only_snapshot,
            'exchange_only' => (bool) $row->exchange_only_snapshot,
            'acquired_at' => CarbonImmutable::parse($row->acquired_at)->toIso8601String(),
            'storage_expires_at' => CarbonImmutable::parse(
                $row->storage_expires_at
            )->toIso8601String(),
            'draw_result_id' => $row->draw_result_public_id,
            'allowed_actions' => $actions,
            'display' => $prize,
            'rank' => $rank,
        ];
    }

    /** @return array<string, array{allowed: bool, unavailable_reason: string|null}> */
    public function prizeAllowedActions(
        object $prize,
        CarbonImmutable $now,
        bool $hasActivePaymentHold
    ): array {
        $commonReason = match (true) {
            $hasActivePaymentHold => 'payment_hold',
            $prize->status !== 'stored' => 'status_not_actionable',
            CarbonImmutable::parse($prize->storage_expires_at)->lessThanOrEqualTo($now) =>
                'storage_expired',
            default => null,
        };
        $shipping = $this->actionState($prize->exchange_only_snapshot ? 'exchange_only' : $commonReason);
        $pointExchange = $this->actionState(
            $commonReason ?? match (true) {
                (bool) $prize->shipping_only_snapshot => 'shipping_only',
                (int) $prize->exchange_point_snapshot <= 0 => 'exchange_points_unavailable',
                default => null,
            }
        );

        return [
            'shipping' => $shipping,
            'point_exchange' => $pointExchange,
            'selection' => $this->actionState(
                $shipping['allowed'] || $pointExchange['allowed'] ? null : $commonReason
            ),
        ];
    }

    /** @return array{allowed: bool, unavailable_reason: string|null} */
    private function actionState(?string $reason): array
    {
        return [
            'allowed' => $reason === null,
            'unavailable_reason' => $reason,
        ];
    }

    private function ownedAddress(User $user, string $publicId): ShippingAddress
    {
        $address = ShippingAddress::query()
            ->where('user_id', $user->id)
            ->where('public_id', $publicId)
            ->first();
        if ($address === null) {
            throw $this->notFound('SHIPPING_ADDRESS_NOT_FOUND');
        }

        return $address;
    }

    /** @param array<string, string|null> $input @return array<string, string|null> */
    private function validatedAddress(array $input): array
    {
        $limits = [
            'recipient_name' => 120,
            'postal_code' => 16,
            'prefecture' => 32,
            'city' => 120,
            'street' => 191,
            'building' => 191,
            'phone_number' => 32,
        ];
        $result = [];
        foreach ($limits as $field => $maximum) {
            $value = $input[$field] ?? null;
            if ($field === 'building' && ($value === null || trim((string) $value) === '')) {
                $result[$field] = null;
                continue;
            }
            if (! is_string($value) || trim($value) === '' || mb_strlen($value) > $maximum) {
                throw new V2PrizeShippingException(
                    'INVALID_SHIPPING_ADDRESS',
                    422,
                    'The Shipping Address is invalid.'
                );
            }
            $result[$field] = trim($value);
        }

        return $result;
    }

    /** @param array<string, string|null> $plain @return array<string, string|null> */
    private function encryptedAddress(array $plain, bool $snapshot = false): array
    {
        $suffix = $snapshot ? '_ciphertext' : '_ciphertext';
        $result = [];
        foreach ([
            'recipient_name',
            'postal_code',
            'prefecture',
            'city',
            'street',
            'building',
            'phone_number',
        ] as $field) {
            $result[$field.$suffix] = $plain[$field] === null
                ? null
                : Crypt::encryptString($plain[$field]);
        }
        $canonical = implode("\n", array_map(
            static fn ($value): string => $value ?? '',
            array_values($plain)
        ));
        $result[$snapshot ? 'address_snapshot_hash' : 'correlation_hash'] = hash_hmac(
            'sha256',
            $canonical,
            $this->piiCorrelationKey()
        );

        return $result;
    }

    /** @return array<string, string|null> */
    private function decryptedAddress(object $address): array
    {
        $result = [];
        foreach ([
            'recipient_name',
            'postal_code',
            'prefecture',
            'city',
            'street',
            'building',
            'phone_number',
        ] as $field) {
            $ciphertext = $address->{$field.'_ciphertext'};
            $result[$field] = $ciphertext === null ? null : Crypt::decryptString($ciphertext);
        }

        return $result;
    }

    /** @return array<string, mixed> */
    private function address(ShippingAddress $address, bool $full): array
    {
        $plain = $this->decryptedAddress($address);
        if (! $full) {
            return [
                'id' => $address->public_id,
                'recipient_name_masked' => $this->mask($plain['recipient_name']),
                'postal_code_masked' => $this->mask($plain['postal_code']),
                'phone_number_masked' => $this->mask($plain['phone_number']),
                'updated_at' => $address->updated_at?->toIso8601String(),
            ];
        }

        return [
            'id' => $address->public_id,
            ...$plain,
            'created_at' => $address->created_at?->toIso8601String(),
            'updated_at' => $address->updated_at?->toIso8601String(),
        ];
    }

    private function mask(?string $value): ?string
    {
        if ($value === null || $value === '') {
            return $value;
        }

        return mb_substr($value, 0, 1).str_repeat('*', min(7, max(2, mb_strlen($value) - 1)));
    }

    /** @return array<string, mixed> */
    private function shippingPage(
        \Illuminate\Database\Query\Builder $query,
        ?string $cursor,
        int $limit,
        bool $admin
    ): array {
        $limit = $this->limit($limit);
        $after = $this->decodeCursor($cursor);
        $rows = $query
            ->when(
                $after !== null,
                fn ($builder) => $builder->where('shipping_requests.id', '<', $after)
            )
            ->orderByDesc('shipping_requests.id')
            ->limit($limit + 1)
            ->get();
        $hasMore = $rows->count() > $limit;
        $pageRows = $rows->take($limit);
        $counts = DB::table('shipping_request_items')
            ->whereIn('shipping_request_id', $pageRows->pluck('id')->all())
            ->selectRaw('shipping_request_id, COUNT(*) AS prize_count')
            ->groupBy('shipping_request_id')
            ->pluck('prize_count', 'shipping_request_id');
        $items = $pageRows->map(
            fn (object $row): array => $this->shippingSummary(
                $row,
                (int) ($counts[$row->id] ?? 0),
                $admin
            )
        )->all();

        return [
            'items' => $items,
            'next_cursor' => $hasMore && $items !== []
                ? $this->encodeCursor((int) $rows->get($limit - 1)->id)
                : null,
        ];
    }

    /** @return array<string, mixed> */
    private function shippingSummary(object $request, int $prizeCount, bool $admin): array
    {
        $result = [
            'id' => $request->public_id,
            'status' => $request->status,
            'prize_count' => $prizeCount,
            'requested_at' => $request->requested_at === null
                ? null
                : CarbonImmutable::parse($request->requested_at)->toIso8601String(),
            'shipped_at' => $request->shipped_at === null
                ? null
                : CarbonImmutable::parse($request->shipped_at)->toIso8601String(),
            'carrier_code' => $request->carrier_code,
        ];
        if ($admin) {
            $result['user_id'] = (string) $request->user_public_id;
            $result['created_at'] = CarbonImmutable::parse($request->created_at)->utc()
                ->toIso8601String();
        }

        return $result;
    }

    /** @return array<string, mixed> */
    private function shipping(ShippingRequest $request, bool $detail, bool $admin): array
    {
        $prizeIds = DB::table('shipping_request_items as item')
            ->join('user_prizes as prize', 'prize.id', '=', 'item.user_prize_id')
            ->where('item.shipping_request_id', $request->id)
            ->orderBy('item.id')
            ->pluck('prize.public_id')
            ->all();
        $result = [
            'id' => $request->public_id,
            'status' => $request->status,
            'prize_count' => count($prizeIds),
            'requested_at' => $request->requested_at?->toIso8601String(),
            'shipped_at' => $request->shipped_at?->toIso8601String(),
            'carrier_code' => $request->carrier_code,
        ];
        if ($detail) {
            $result['prize_ids'] = $prizeIds;
            $result['tracking_number'] = $request->tracking_number_ciphertext === null
                ? null
                : Crypt::decryptString($request->tracking_number_ciphertext);
            $result['shipping_address'] = $this->decryptedAddress($request);
            $result['status_history'] = DB::table('shipping_request_status_histories')
                ->where('shipping_request_id', $request->id)
                ->orderBy('id')
                ->get(['from_status', 'to_status', 'reason_code', 'occurred_at'])
                ->map(static fn (object $history): array => [
                    'from_status' => $history->from_status,
                    'to_status' => $history->to_status,
                    'reason_code' => $history->reason_code,
                    'occurred_at' => CarbonImmutable::parse(
                        $history->occurred_at
                    )->toIso8601String(),
                ])->all();
            if ($admin) {
                $result['user_id'] = (string) DB::table('users')
                    ->where('id', $request->user_id)
                    ->value('public_id');
                $result['created_at'] = $request->created_at?->utc()->toIso8601String();
                $result['items'] = $this->adminShippingItems([(int) $request->id])
                    ->get((int) $request->id, collect())
                    ->values()
                    ->all();
            }
        }

        return $result;
    }

    /**
     * @param list<int> $shippingRequestIds
     * @return Collection<int, Collection<int, array{user_prize_id: string, product_id: string, name: string}>>
     */
    private function adminShippingItems(array $shippingRequestIds): Collection
    {
        return DB::table('shipping_request_items as item')
            ->join('user_prizes as ownership', 'ownership.id', '=', 'item.user_prize_id')
            ->join('draw_results as result', 'result.id', '=', 'ownership.draw_result_id')
            ->leftJoin('catalog_gacha_version_prizes as version_prize', 'version_prize.id', '=', 'ownership.gacha_version_prize_id')
            ->leftJoin('catalog_prizes as catalog_prize', 'catalog_prize.id', '=', 'version_prize.prize_id')
            ->leftJoin('content_banners as banner', function ($join): void {
                $join->on('banner.external_id', '=', 'catalog_prize.external_id')->where('banner.status', '<>', 'archived');
            })
            ->whereIn('item.shipping_request_id', $shippingRequestIds)
            ->orderBy('item.id')
            ->get([
                'item.shipping_request_id',
                'catalog_prize.external_id',
                'banner.model_number',
                'ownership.public_id as user_prize_id',
                'result.display_snapshot',
            ])
            ->map(function (object $item): array {
                $snapshot = is_string($item->display_snapshot)
                    ? json_decode($item->display_snapshot, true, 32, JSON_THROW_ON_ERROR)
                    : (array) $item->display_snapshot;
                $prize = is_array($snapshot['prize'] ?? null) ? $snapshot['prize'] : null;
                if (
                    $prize === null
                    || ! is_string($prize['id'] ?? null)
                    || ! is_string($prize['name'] ?? null)
                ) {
                    throw new V2PrizeShippingException(
                        'USER_PRIZE_PRESENTATION_UNAVAILABLE',
                        500,
                        'The User Prize presentation is unavailable.'
                    );
                }

                return [
                    'shipping_request_id' => (int) $item->shipping_request_id,
                    'external_id' => $item->external_id,
                    'model_number' => $item->model_number,
                    'image' => V2AdminPrizeSnapshotAsset::fromSnapshot(
                        is_array($prize['presentation_asset'] ?? null) ? $prize['presentation_asset'] : null
                    ),
                    'user_prize_id' => (string) $item->user_prize_id,
                    'product_id' => $prize['id'],
                    'name' => $prize['name'],
                ];
            })
            ->groupBy('shipping_request_id')
            ->map(static fn (Collection $items): Collection => $items->map(
                static fn (array $item): array => [
                    'user_prize_id' => $item['user_prize_id'],
                    'product_id' => $item['product_id'],
                    'name' => $item['name'],
                    'external_id' => $item['external_id'],
                    'model_number' => $item['model_number'],
                    'image' => $item['image'],
                ]
            ));
    }

    private function changePrizeStatus(
        object $prize,
        string $to,
        string $actorType,
        ?string $actorPublicId,
        ?string $actorRole,
        string $reason,
        string $requestId,
        CarbonImmutable $occurredAt,
        array $extra = []
    ): void {
        if (array_key_exists('terminal_at', $extra)) {
            $extra['terminal_at'] = V2DatabaseTimestamp::format($extra['terminal_at']);
        }
        $from = $prize->status;
        $closureForfeit = $to === 'forfeited' && in_array($from, ['shipping_requested', 'packing', 'hold'], true)
            && DB::table('account_closures')->where('user_id', $prize->user_id)->exists();
        if (! $closureForfeit && ! in_array($to, self::USER_PRIZE_TRANSITIONS[$from] ?? [], true)) {
            throw new V2PrizeShippingException(
                'PRIZE_TRANSITION_NOT_ALLOWED',
                409,
                'The User Prize transition is not allowed.'
            );
        }
        DB::table('user_prizes')->where('id', $prize->id)->update([
            'status' => $to,
            'updated_at' => V2DatabaseTimestamp::format($occurredAt),
            ...$extra,
        ]);
        DB::table('user_prize_status_histories')->insert([
            'user_prize_id' => $prize->id,
            'from_status' => $from,
            'to_status' => $to,
            'actor_type' => $actorType,
            'actor_public_id' => $actorPublicId,
            'actor_role' => $actorRole,
            'reason_code' => $this->reason($reason),
            'request_id' => $requestId,
            'occurred_at' => V2DatabaseTimestamp::format($occurredAt),
            'created_at' => V2DatabaseTimestamp::format($occurredAt),
        ]);
        app(\App\Domain\Integrations\Notion\NotionSyncService::class)->afterBusinessCommit();
    }

    private function shippingHistory(
        ShippingRequest $shipping,
        ?string $from,
        string $to,
        string $actorType,
        string $actorPublicId,
        ?string $actorRole,
        string $reason,
        string $requestId,
        CarbonImmutable $occurredAt,
        ?string $trackingNumber = null
    ): void {
        DB::table('shipping_request_status_histories')->insert([
            'shipping_request_id' => $shipping->id,
            'from_status' => $from,
            'to_status' => $to,
            'actor_type' => $actorType,
            'actor_public_id' => $actorPublicId,
            'actor_role' => $actorRole,
            'reason_code' => $this->reason($reason),
            'carrier_code' => $shipping->carrier_code,
            'tracking_correlation_hash' => $trackingNumber === null
                ? null
                : hash_hmac('sha256', $trackingNumber, $this->piiCorrelationKey()),
            'shipped_at' => V2DatabaseTimestamp::format($shipping->shipped_at),
            'request_id' => $requestId,
            'occurred_at' => V2DatabaseTimestamp::format($occurredAt),
            'created_at' => V2DatabaseTimestamp::format($occurredAt),
        ]);
    }

    private function assertNoActiveHold(array $prizeIds): void
    {
        $hold = DB::query()
            ->fromSub($this->activePaymentHoldQuery(), 'active_payment_hold')
            ->whereIn('user_prize_id', $prizeIds)
            ->exists();
        if ($hold) {
            throw new V2PrizeShippingException(
                'PRIZE_ON_PAYMENT_HOLD',
                409,
                'The Prize is held by a Payment Adjustment.'
            );
        }
    }

    private function activePaymentHoldQuery(): \Illuminate\Database\Query\Builder
    {
        return DB::table('payment_adjustment_prize_actions')
            ->select('user_prize_id')
            ->whereIn('action_type', ['hold', 'return_request'])
            ->whereIn('status', ['pending', 'completed', 'manual_review'])
            ->groupBy('user_prize_id');
    }

    /** @return array{string, ?CarbonImmutable, ?CarbonImmutable} */
    private function shippingFilters(mixed $status, mixed $dateFrom, mixed $dateTo): array
    {
        $statuses = [
            'all',
            'requested',
            'packing',
            'shipped',
            'delivered',
            'hold',
            'return_requested',
            'returned',
            'canceled',
        ];
        if (! is_string($status) || ! in_array($status, $statuses, true)) {
            throw $this->invalidShippingQuery();
        }
        $from = $this->shippingDate($dateFrom);
        $to = $this->shippingDate($dateTo);
        if ($from !== null && $to !== null && $to->lessThan($from)) {
            throw $this->invalidShippingQuery();
        }

        return [$status, $from, $to];
    }

    private function shippingDate(mixed $value): ?CarbonImmutable
    {
        if ($value === null || $value === '') {
            return null;
        }
        if (! is_string($value)) {
            throw $this->invalidShippingQuery();
        }
        try {
            $date = CarbonImmutable::createFromFormat('!Y-m-d', $value, 'Asia/Tokyo');
        } catch (Throwable) {
            throw $this->invalidShippingQuery();
        }
        if ($date->format('Y-m-d') !== $value) {
            throw $this->invalidShippingQuery();
        }

        return $date;
    }

    private function optionalShippingValue(?string $value, int $maximum): ?string
    {
        if ($value === null || trim($value) === '') {
            return null;
        }
        $value = trim($value);
        if (mb_strlen($value) > $maximum) {
            throw $this->invalidShippingQuery();
        }

        return $value;
    }

    private function invalidShippingQuery(): V2PrizeShippingException
    {
        return new V2PrizeShippingException(
            'ADMIN_SHIPPING_REQUEST_INVALID',
            422,
            'The Shipping Request input is invalid.'
        );
    }

    private function shippingStatusLabel(string $status): string
    {
        return match ($status) {
            'requested' => '未配送',
            'packing' => '配送手配済み',
            'shipped' => '配送済み',
            'delivered' => '配送完了',
            'hold' => '保留',
            'return_requested' => '返送依頼中',
            'returned' => '返送済み',
            'canceled' => '取消',
            default => $status,
        };
    }

    private function prizeStatusForShipping(string $shippingStatus): string
    {
        return match ($shippingStatus) {
            'requested' => 'shipping_requested',
            'packing' => 'packing',
            'shipped' => 'shipped',
            'delivered' => 'delivered',
            'hold' => 'hold',
            'return_requested' => 'return_requested',
            'returned' => 'returned',
            'canceled' => 'stored',
            default => throw new V2PrizeShippingException(
                'SHIPPING_TRANSITION_NOT_ALLOWED',
                409,
                'The Shipping transition is not allowed.'
            ),
        };
    }

    private function claim(string $scope, User $user, string $key, array $request): object
    {
        try {
            return $this->idempotency->claim($scope, 'user', $user->public_id, $key, $request);
        } catch (V2PointException $exception) {
            throw match ($exception->getMessage()) {
                'IDEMPOTENCY_KEY_REUSED' => new V2PrizeShippingException(
                    'IDEMPOTENCY_KEY_REUSED',
                    409,
                    'The Idempotency Key was used for a different request.'
                ),
                'IDEMPOTENCY_REQUEST_IN_PROGRESS' => new V2PrizeShippingException(
                    'IDEMPOTENCY_REQUEST_IN_PROGRESS',
                    409,
                    'The request is still processing.',
                    true
                ),
                default => new V2PrizeShippingException(
                    'IDEMPOTENCY_FAILURE',
                    422,
                    'The Idempotency boundary rejected the request.'
                ),
            };
        }
    }

    private function transaction(callable $callback): mixed
    {
        try {
            return app(\App\Domain\Point\Services\V2PointTransactionRunner::class)->run($callback);
        } catch (V2PrizeShippingException $exception) {
            throw $exception;
        } catch (QueryException $exception) {
            if (in_array($exception->getCode(), ['40001', '40P01'], true)) {
                throw new V2PrizeShippingException(
                    'CONCURRENT_OPERATION_RETRY_EXHAUSTED',
                    409,
                    'The concurrent operation could not be completed.',
                    true
                );
            }
            throw $exception;
        }
    }

    /** @param list<string> $targetPublicIds */
    private function transactionWithHoldAudit(
        callable $callback,
        User $user,
        string $action,
        string $targetType,
        array $targetPublicIds,
        string $requestId
    ): mixed {
        try {
            return $this->transaction($callback);
        } catch (V2PrizeShippingException $exception) {
            if ($exception->errorCode === 'PRIZE_ON_PAYMENT_HOLD') {
                $this->audit->record($action, $this->auditAttributes(
                    $user,
                    $targetType,
                    null,
                    $requestId,
                    [
                        'selection_correlation_hash' => hash(
                            'sha256',
                            implode("\n", $targetPublicIds)
                        ),
                    ]
                ) + [
                    'outcome' => 'failure',
                    'reason_code' => strtolower($exception->errorCode),
                ]);
            }

            throw $exception;
        }
    }

    /** @param list<string> $ids @return list<string> */
    private function publicIds(array $ids): array
    {
        if ($ids === [] || count($ids) > 100) {
            throw new V2PrizeShippingException(
                'INVALID_PRIZE_SELECTION',
                422,
                'The Prize selection is invalid.'
            );
        }
        $result = array_values(array_unique($ids));
        sort($result, SORT_STRING);
        $invalid = false;
        foreach ($result as $id) {
            if (! is_string($id) || ! Str::isUuid($id)) {
                $invalid = true;
                break;
            }
        }
        if (count($result) !== count($ids) || $invalid) {
            throw new V2PrizeShippingException(
                'INVALID_PRIZE_SELECTION',
                422,
                'The Prize selection is invalid.'
            );
        }

        return $result;
    }

    private function idempotencyKey(string $key): void
    {
        $length = strlen($key);
        if (
            $length < (int) config('v2_prize_shipping.idempotency_key_minimum', 16)
            || $length > (int) config('v2_prize_shipping.idempotency_key_maximum', 128)
        ) {
            throw new V2PrizeShippingException(
                'INVALID_IDEMPOTENCY_KEY',
                422,
                'The Idempotency Key is invalid.'
            );
        }
    }

    private function limit(int $limit): int
    {
        $maximum = (int) config('v2_prize_shipping.cursor_page_size_maximum', 100);
        if ($limit < 1 || $limit > $maximum) {
            throw new V2PrizeShippingException(
                'INVALID_PAGINATION',
                422,
                'The pagination input is invalid.'
            );
        }

        return $limit;
    }

    private function encodeCursor(int $id, ?string $scope = null): string
    {
        return rtrim(strtr(base64_encode(($scope === null ? '' : $scope.':').$id), '+/', '-_'), '=');
    }

    private function decodeCursor(?string $cursor, ?string $scope = null): ?int
    {
        if ($cursor === null || $cursor === '') {
            return null;
        }
        $decoded = base64_decode(strtr($cursor, '-_', '+/'), true);
        if ($scope !== null) {
            $prefix = $scope.':';
            $decoded = is_string($decoded) && str_starts_with($decoded, $prefix) ? substr($decoded, strlen($prefix)) : false;
        }
        if ($decoded === false || ! ctype_digit($decoded) || (int) $decoded < 1) {
            throw new V2PrizeShippingException(
                'INVALID_CURSOR',
                422,
                'The cursor is invalid.'
            );
        }

        return (int) $decoded;
    }

    private function piiCorrelationKey(): string
    {
        $key = config('v2_prize_shipping.address_hmac_key');
        if (! is_string($key) || $key === '') {
            throw new V2PrizeShippingException(
                'PII_PROTECTION_UNAVAILABLE',
                503,
                'PII protection is unavailable.'
            );
        }
        if (str_starts_with($key, 'base64:')) {
            $decoded = base64_decode(substr($key, 7), true);
            if ($decoded === false || strlen($decoded) < 32) {
                throw new V2PrizeShippingException(
                    'PII_PROTECTION_UNAVAILABLE',
                    503,
                    'PII protection is unavailable.'
                );
            }

            return $decoded;
        }
        if (strlen($key) < 32) {
            throw new V2PrizeShippingException(
                'PII_PROTECTION_UNAVAILABLE',
                503,
                'PII protection is unavailable.'
            );
        }

        return $key;
    }

    private function reason(string $reason): string
    {
        $value = Str::snake(trim($reason));

        return preg_match('/\A[a-z][a-z0-9_]{0,63}\z/', $value)
            ? $value
            : 'shipping_status_updated';
    }

    private function assertSmsVerified(User $user, bool $lock = false): void
    {
        if ($lock) {
            User::query()->whereKey($user->getKey())->lockForUpdate()->firstOrFail();
        }
        $verified = app(\App\Domain\Identity\Services\V2SmsVerificationService::class)->isVerified($user);
        if (! $verified) {
            throw new V2PrizeShippingException(
                'SMS_VERIFICATION_REQUIRED',
                403,
                'SMS phone verification is required.'
            );
        }
    }

    private function notFound(string $code): V2PrizeShippingException
    {
        return new V2PrizeShippingException($code, 404, 'The requested resource was not found.');
    }

    /** @return array<string, mixed> */
    private function auditAttributes(
        User|Admin $actor,
        string $targetType,
        ?string $targetPublicId,
        string $requestId,
        array $metadata = [],
        ?string $permission = null
    ): array {
        $admin = $actor instanceof Admin;

        return [
            'actor_type' => $admin ? 'admin' : 'user',
            'actor_public_id' => $actor->public_id,
            'actor_role' => $admin ? $actor->role->value : null,
            'auth_realm' => $admin ? 'admin' : 'user',
            'target_type' => $targetType,
            'target_public_id' => $targetPublicId,
            'request_id' => $requestId,
            'metadata' => [
                ...$metadata,
                ...($permission === null ? [] : ['permission' => $permission]),
            ],
        ];
    }
}
