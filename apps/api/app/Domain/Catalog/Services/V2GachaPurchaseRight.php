<?php

namespace App\Domain\Catalog\Services;

use App\Domain\Payment\V2\Services\V2PaymentCommercialQuery;
use Carbon\CarbonImmutable;
use Illuminate\Database\Query\Builder;
use Illuminate\Support\Facades\DB;

final class V2GachaPurchaseRight
{
    public static function end(?string $saved, ?string $scheduled, CarbonImmutable $at): ?CarbonImmutable
    {
        $end = $saved === null ? null : CarbonImmutable::parse($saved);
        if ($scheduled !== null) {
            $deadline = CarbonImmutable::parse($scheduled);
            if ($deadline <= $at && ($end === null || $deadline < $end)) {
                $end = $deadline;
            }
        }

        return $end;
    }

    public static function settings(object $row, CarbonImmutable $now): ?array
    {
        if (! isset($row->purchase_right_unit_amount)) {
            return null;
        }

        return [
            'unit_amount' => (int) $row->purchase_right_unit_amount,
            'max_count' => $row->purchase_right_max_count === null ? null : (int) $row->purchase_right_max_count,
            'counting_started_at' => CarbonImmutable::parse($row->first_published_at)->toIso8601ZuluString(),
            'closed' => self::end($row->purchase_right_closed_at, $row->publish_end_at, $now) !== null,
        ];
    }

    public static function isClosed(object $gacha, ?object $version, CarbonImmutable $now): bool
    {
        return isset($version->purchase_right_unit_amount) && $gacha->first_published_at !== null
            && self::end($gacha->purchase_right_closed_at, $gacha->current_publish_end_at, $now) !== null;
    }

    /** Called while holding the gacha row lock in the terminating operation. */
    public static function close(object $gacha, CarbonImmutable $at): void
    {
        if ($gacha->purchase_right_closed_at !== null) {
            return;
        }
        $end = self::end(null, $gacha->current_publish_end_at, $at) ?? $at;
        DB::table('catalog_gachas')->where('id', $gacha->id)->whereNull('purchase_right_closed_at')
            ->update(['purchase_right_closed_at' => $end->format('Y-m-d H:i:s.uP'),
                'revision' => DB::raw('revision + 1'), 'updated_at' => DB::raw('CURRENT_TIMESTAMP')]);
    }

    public static function closeIfWithdrawn(object $gacha, object $version, CarbonImmutable $at): void
    {
        if (isset($version->purchase_right_unit_amount) && $gacha->active_draw_state_id !== null
            && ! DB::table('prize_inventories')->where('gacha_draw_state_id', $gacha->active_draw_state_id)
                ->where('available_quantity', '>', 0)->exists()) {
            self::close($gacha, $at);
        }
    }

    /**
     * Each input is a published version and its gacha's authoritative window.
     * With no user filter, include commercial purchasers even if later refunded.
     */
    public static function balances(array $rows, CarbonImmutable $now, ?int $userId, bool $atExportCutoff = false): Builder
    {
        $cutoff = $atExportCutoff ? $now->format('Y-m-d H:i:s.uP') : null;
        $windows = [];
        foreach ($rows as $row) {
            if (! isset($row->purchase_right_unit_amount)) {
                continue;
            }
            $end = self::end($row->purchase_right_closed_at, $row->publish_end_at, $now);
            if (! $atExportCutoff) {
                $end = $now->min($end ?? $now);
            }
            $windows[] = [
                'gacha_id' => $row->gacha_internal_id,
                'unit' => $row->purchase_right_unit_amount,
                'cap' => $row->purchase_right_max_count,
                'started' => $row->first_published_at,
                // The sale end is exclusive. An open sale has only the inclusive export cutoff.
                'ended' => $end?->format('Y-m-d H:i:s.uP') ?? 'infinity',
            ];
        }
        $scope = DB::query()->fromRaw('jsonb_to_recordset(?::jsonb) as w(gacha_id bigint, unit numeric, cap integer, started timestamptz, ended timestamptz)',
            [json_encode($windows, JSON_THROW_ON_ERROR)]);
        if ($userId !== null) {
            $scope->selectRaw('w.*, ?::bigint as user_id', [$userId]);
        } else {
            $users = DB::table('payments as p')->select('p.user_id')->distinct()
                ->tap(fn (Builder $query) => V2PaymentCommercialQuery::apply($query, 'p.id'))
                ->where('p.status', 'succeeded')->whereColumn('p.succeeded_at', '>=', 'w.started')
                ->whereColumn('p.succeeded_at', '<', 'w.ended');
            if ($cutoff !== null) {
                $users->where('p.succeeded_at', '<=', $cutoff);
            }
            $scope->joinLateral($users, 'buyers')->select('w.*', 'buyers.user_id');
        }
        $amount = V2GachaPurchaseCondition::qualifyingPayments($cutoff)
            ->whereColumn('purchase.user_id', 's.user_id')->whereColumn('purchase.succeeded_at', '>=', 's.started')
            ->whereColumn('purchase.succeeded_at', '<', 's.ended')->selectRaw('coalesce(sum(purchase.amount::numeric), 0)');
        $used = DB::table('draw_requests as d')->join('gacha_draw_states as state', 'state.id', '=', 'd.gacha_draw_state_id')
            ->whereColumn('state.gacha_id', 's.gacha_id')->whereColumn('d.user_id', 's.user_id')
            ->where('d.status', 'completed')->where('d.is_qa_draw', false)->selectRaw('coalesce(sum(d.executed_count::numeric), 0)');
        if ($cutoff !== null) {
            $used->where('d.completed_at', '<=', $cutoff);
        }
        // Keep PostgreSQL from inlining the correlated sums into each derived balance field.
        $totals = DB::query()->fromSub($scope, 's')->select('s.*')->selectSub($amount, 'counted_amount')->selectSub($used, 'used_count')->offset(0);
        $earned = DB::query()->fromSub($totals, 'totals')->select('totals.*')
            ->selectRaw('least(div(counted_amount, unit), cap) as earned_count');

        return DB::query()->fromSub($earned, 'earned')->select('gacha_id', 'user_id', 'counted_amount', 'earned_count', 'used_count')
            ->selectRaw('greatest(0, earned_count - used_count) as remaining_count')
            ->selectRaw('case when greatest(earned_count, used_count) >= cap then null
                else (greatest(earned_count, used_count) + 1) * unit - counted_amount end as amount_to_next');
    }

    public static function progress(object $balance): array
    {
        return [
            'counted_amount' => (string) $balance->counted_amount,
            'earned_count' => (string) $balance->earned_count,
            'used_count' => (string) $balance->used_count,
            'remaining_count' => (string) $balance->remaining_count,
            'amount_to_next' => $balance->amount_to_next === null ? null : (string) $balance->amount_to_next,
        ];
    }
}
