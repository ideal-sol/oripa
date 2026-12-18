<?php

namespace App\Domain\Reporting\Services;

use App\Domain\Audit\V2\Services\V2AuditLogService;
use App\Domain\Catalog\Services\V2GachaPurchaseRight;
use App\Domain\Identity\Contracts\V2AdminAuthorizationContext;
use App\Domain\Identity\Services\V2AdminFreshMfaAuthorizer;
use App\Domain\Reporting\Exceptions\V2ReportingException;
use Carbon\CarbonImmutable;
use Illuminate\Database\Query\Builder;
use Symfony\Component\HttpFoundation\StreamedResponse;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Str;

final class V2GachaPurchaseRightReport
{
    public const COLUMNS = ['user_id', 'counted_amount', 'earned_count', 'used_count', 'remaining_count'];
    private const PAGE_SIZE = 50;

    public function __construct(
        private readonly V2AdminFreshMfaAuthorizer $authorization,
        private readonly V2AuditLogService $audit,
        private readonly V2CsvWriter $csv
    ) {}

    public function page(V2AdminAuthorizationContext $context, string $id, array $filters): array
    {
        $this->authorization->authorizeReporting($context);
        $page = filter_var($filters['page'] ?? 1, FILTER_VALIDATE_INT, ['options' => ['min_range' => 1, 'max_range' => 2147483647]]);
        if ($page === false) {
            throw new V2ReportingException('EXPORT_FILTER_INVALID', 422, 'Invalid page.');
        }
        $rows = $this->rows($id, $filters)->offset(($page - 1) * self::PAGE_SIZE)->limit(self::PAGE_SIZE + 1)->get();
        return ['data' => $rows->take(self::PAGE_SIZE)->values()->all(), 'has_more' => $rows->count() > self::PAGE_SIZE];
    }

    public function export(V2AdminAuthorizationContext $context, string $id, array $filters): StreamedResponse
    {
        $admin = $this->authorization->authorizeReporting($context, true);
        $maximum = (int) config('v2_reporting.streaming_max_rows');
        if ($maximum < 1 || (int) config('v2_reporting.async_row_threshold') !== $maximum + 1) {
            throw new \RuntimeException('Reporting Export threshold configuration is invalid.');
        }
        $rows = $this->rows($id, $filters)->limit($maximum + 1)->get();
        if ($rows->count() > $maximum) {
            throw new V2ReportingException('EXPORT_ASYNC_REQUIRED', 422, 'The export exceeds the streaming row limit.');
        }
        $audit = [
            'request_id' => $context->requestId, 'actor_type' => 'admin', 'actor_public_id' => $admin->public_id,
            'actor_role' => $admin->role->value, 'auth_realm' => 'admin', 'outcome' => 'success',
            'session_correlation_hash' => $context->sessionCorrelationHash,
            'metadata' => ['report_type' => 'gacha_purchase_rights', 'mode' => 'stream', 'gacha_public_id' => $id, 'row_count' => $rows->count()],
        ];
        $this->audit->record('report.export.started', $audit);
        return response()->streamDownload(function () use ($rows, $audit): void {
            $stream = fopen('php://output', 'wb');
            try {
                $this->csv->write($stream, self::COLUMNS, $rows->lazy()->map(fn ($row) => (array) $row));
                $this->audit->record('report.export.succeeded', $audit);
            } finally {
                fclose($stream);
            }
        }, 'gacha-purchase-rights.csv', [
            'Content-Type' => 'text/csv; charset=UTF-8', 'Cache-Control' => 'private, no-store',
            'X-Content-Type-Options' => 'nosniff', 'X-Request-Id' => $context->requestId, 'X-Oripa-Api-Version' => '2',
        ]);
    }

    public function rows(string $id, array $filters, ?CarbonImmutable $cutoff = null): Builder
    {
        $remaining = $filters['remaining_only'] ?? 'false';
        if (! in_array($remaining, ['false', 'true', '0', '1'], true)) {
            throw new V2ReportingException('EXPORT_FILTER_INVALID', 422, 'Invalid remaining filter.');
        }
        $row = DB::table('catalog_gachas as g')->join('catalog_gacha_versions as v', 'v.gacha_id', '=', 'g.id')
            ->where(Str::isUuid($id) ? 'g.public_id' : 'g.public_code', $id)->where('g.gacha_type', 'standard')->whereNotNull('v.published_at')
            ->whereNotNull('v.purchase_right_unit_amount')->orderByDesc('v.published_at')->orderByDesc('v.version_number')
            ->first(['g.id as gacha_internal_id', 'g.first_published_at', 'g.current_publish_end_at as publish_end_at',
                'g.purchase_right_closed_at', 'v.purchase_right_unit_amount', 'v.purchase_right_max_count']);
        if ($row === null) {
            throw new V2ReportingException('CATALOG_RESOURCE_NOT_FOUND', 404, 'Published purchase rights are unavailable.');
        }
        $balances = V2GachaPurchaseRight::balances([$row], $cutoff ?? CarbonImmutable::now('UTC'), null,
            atExportCutoff: $cutoff !== null);
        return DB::query()->fromSub($balances, 'b')->join('users as u', 'u.id', '=', 'b.user_id')
            ->select('u.public_id as user_id', 'b.counted_amount', 'b.earned_count', 'b.used_count', 'b.remaining_count')
            ->when(in_array($remaining, ['true', '1'], true), fn (Builder $query) => $query->where('b.remaining_count', '>=', 1))
            ->orderByDesc('b.remaining_count')->orderBy('u.public_id');
    }
}
