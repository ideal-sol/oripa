<?php

namespace App\Domain\Catalog\Services;

use App\Domain\Payment\V2\Services\V2PaymentCommercialQuery;
use App\Domain\Catalog\Exceptions\V2CatalogException;
use Illuminate\Database\Query\Builder;
use Illuminate\Support\Facades\DB;

final class V2GachaPurchaseCondition
{
    public const FIELDS = ['purchase_count_mode', 'purchase_count_value', 'purchase_amount_mode', 'purchase_amount_value',
        'purchase_right_unit_amount', 'purchase_right_max_count'];

    public static function validate(array $input): array
    {
        $result = [];
        $errors = [];
        foreach (['purchase_count' => 1000000, 'purchase_amount' => 9007199254740991] as $field => $maximum) {
            $mode = array_key_exists($field.'_mode', $input) ? $input[$field.'_mode'] : 'none';
            $value = $input[$field.'_value'] ?? null;
            $prefix = $field === 'purchase_count' ? 'COUNT' : 'AMOUNT';
            if (! in_array($mode, ['none', 'eq', 'gte', 'lt'], true) || ($mode === 'none' && $value !== null)) {
                $errors[$field.'_mode'][] = $prefix.'_MODE_INVALID';
            } elseif ($mode !== 'none') {
                if ($value === null || $value === '') {
                    $errors[$field.'_value'][] = $prefix.'_REQUIRED';
                } elseif (! is_int($value) || $value < ($mode === 'eq' ? 0 : 1) || $value > $maximum) {
                    $errors[$field.'_value'][] = $prefix.'_INVALID';
                }
            }
            $result[$field.'_mode'] = $mode;
            $result[$field.'_value'] = $value;
        }
        $title = $errors === [] ? 'The purchase right configuration is invalid.' : 'The purchase condition is invalid.';
        $unit = $input['purchase_right_unit_amount'] ?? null;
        $cap = $input['purchase_right_max_count'] ?? null;
        $counts = $input['allowed_draw_counts'] ?? [1, 5, 10];
        $countValid = ! isset($errors['purchase_count_mode']) && ! isset($errors['purchase_count_value']);
        $amountValid = ! isset($errors['purchase_amount_mode']) && ! isset($errors['purchase_amount_value']);
        if ($countValid && $amountValid) {
            foreach ([['purchase_count', 'purchase_amount'], ['purchase_amount', 'purchase_count']] as [$zero, $positive]) {
                if ((($result[$zero.'_mode'] === 'eq' && $result[$zero.'_value'] === 0)
                        || ($result[$zero.'_mode'] === 'lt' && $result[$zero.'_value'] === 1))
                    && in_array($result[$positive.'_mode'], ['eq', 'gte'], true) && $result[$positive.'_value'] >= 1) {
                    $errors[$zero.'_mode'][] = $zero === 'purchase_count' ? 'ZERO_COUNT_POSITIVE_AMOUNT' : 'ZERO_AMOUNT_POSITIVE_COUNT';
                    $title = 'The purchase conditions contradict each other.';
                }
            }
        }
        if ($cap !== null && (! is_int($cap) || $cap < 1 || $cap > 1000000)) {
            $errors['purchase_right_max_count'][] = 'CAP_INVALID';
        }
        if ($unit === null && $cap !== null) {
            $errors['purchase_right_unit_amount'][] = 'UNIT_REQUIRED_FOR_CAP';
        } elseif ($unit !== null) {
            if (! is_int($unit) || $unit < 1) {
                $errors['purchase_right_unit_amount'][] = 'UNIT_INVALID';
            } elseif ($unit > 9007199254740991) {
                $errors['purchase_right_unit_amount'][] = 'UNIT_TOO_LARGE';
            } else {
                if (($input['gacha_type'] ?? 'standard') !== 'standard') {
                    $errors['gacha_type'][] = 'STANDARD_ONLY';
                }
                if ($amountValid && $result['purchase_amount_mode'] !== 'none') {
                    $errors['purchase_amount_mode'][] = 'AMOUNT_WITH_RIGHTS';
                }
                if ($countValid && $result['purchase_count_mode'] === 'eq' && $result['purchase_count_value'] === 0) {
                    $errors['purchase_count_mode'][] = 'COUNT_ZERO_WITH_RIGHTS';
                }
                if ($countValid && $result['purchase_count_mode'] === 'lt' && $result['purchase_count_value'] === 1) {
                    $errors['purchase_count_mode'][] = 'COUNT_LT_ONE_WITH_RIGHTS';
                }
                if (! is_array($counts) || ! in_array(1, $counts, true)) {
                    $errors['allowed_draw_counts'][] = 'SINGLE_DRAW_REQUIRED';
                }
            }
        }
        if ($errors !== []) {
            throw new V2CatalogException('CATALOG_MUTATION_INVALID', 422, $title, ['errors' => $errors]);
        }

        return [...$result, 'purchase_right_unit_amount' => $unit, 'purchase_right_max_count' => $cap];
    }

    public static function values(object $version): array
    {
        return [
            'purchase_count_mode' => $version->purchase_count_mode ?? 'none',
            'purchase_count_value' => isset($version->purchase_count_value) ? (int) $version->purchase_count_value : null,
            'purchase_amount_mode' => $version->purchase_amount_mode ?? 'none',
            'purchase_amount_value' => isset($version->purchase_amount_value) ? (int) $version->purchase_amount_value : null,
            'purchase_right_unit_amount' => isset($version->purchase_right_unit_amount) ? (int) $version->purchase_right_unit_amount : null,
            'purchase_right_max_count' => isset($version->purchase_right_max_count) ? (int) $version->purchase_right_max_count : null,
        ];
    }

    public static function aggregate(int $userId): array
    {
        $payments = self::successfulPayments();
        V2PaymentCommercialQuery::apply($payments, 'purchase.id');
        $aggregate = self::withoutReversals($payments)->where('purchase.user_id', $userId)
            ->selectRaw('COUNT(*) AS purchase_count, COALESCE(SUM(purchase.amount), 0) AS purchase_amount')->first();

        return ['purchase_count' => (int) $aggregate->purchase_count, 'purchase_amount' => (int) $aggregate->purchase_amount];
    }

    public static function successfulPayments(?string $cutoff = null): Builder
    {
        return DB::table('payments as purchase')
            ->where('purchase.status', 'succeeded')
            ->when($cutoff !== null, fn (Builder $query) => $query->where('purchase.succeeded_at', '<=', $cutoff));
    }

    public static function withoutReversals(Builder $payments, ?string $cutoff = null): Builder
    {
        return $payments->whereNotExists(function ($query) use ($cutoff): void {
            $query->selectRaw('1')->from('payment_adjustments as adjustment')
                ->whereColumn('adjustment.payment_id', 'purchase.id')
                ->whereIn('adjustment.type', ['refund', 'chargeback'])
                ->where('adjustment.status', 'succeeded');
            if ($cutoff !== null) {
                $query->where('adjustment.succeeded_at', '<=', $cutoff);
            }
        });
    }

    public static function reason(object $version, array $aggregate): ?string
    {
        foreach (['purchase_count', 'purchase_amount'] as $field) {
            $value = $version->{$field.'_value'} ?? null;
            $matches = match ($version->{$field.'_mode'} ?? 'none') {
                'none' => true,
                'eq' => $value !== null && $aggregate[$field] === (int) $value,
                'gte' => $value !== null && $aggregate[$field] >= $value,
                'lt' => $value !== null && $aggregate[$field] < $value,
                default => false,
            };
            if (! $matches) {
                return $field.'_not_eligible';
            }
        }

        return null;
    }

    public static function conditions(object $version): array
    {
        $conditions = [
            'audience' => $version->audience_code,
            'member_rank' => ($version->member_rank_mode ?? 'none') === 'none' ? null
                : \App\Domain\MemberRank\Services\V2MemberRankGachaCondition::presentation($version),
        ];
        foreach (['purchase_count', 'purchase_amount'] as $field) {
            $mode = $version->{$field.'_mode'} ?? 'none';
            $conditions[$field] = $mode === 'none' ? null : ['operator' => $mode, 'value' => (int) $version->{$field.'_value'}];
        }

        return $conditions;
    }

    public static function progress(object $version, ?array $aggregate): ?array
    {
        if ($aggregate === null || (($version->purchase_count_mode ?? 'none') === 'none'
                && ($version->purchase_amount_mode ?? 'none') === 'none')) {
            return null;
        }
        $progress = $aggregate;
        foreach (['purchase_count', 'purchase_amount'] as $field) {
            $progress[$field.'_remaining'] = ($version->{$field.'_mode'} ?? 'none') === 'gte'
                && $aggregate[$field] < $version->{$field.'_value'}
                ? (int) $version->{$field.'_value'} - $aggregate[$field] : null;
        }

        return $progress;
    }
}
