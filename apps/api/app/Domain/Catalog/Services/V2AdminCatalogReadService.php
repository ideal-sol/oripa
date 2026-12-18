<?php

namespace App\Domain\Catalog\Services;

use App\Domain\Catalog\Exceptions\V2CatalogException;
use App\Domain\Identity\Contracts\V2AdminAuthorizationContext;
use App\Domain\Identity\Enums\V2Permission;
use App\Domain\Identity\Services\V2AdminFreshMfaAuthorizer;
use Carbon\CarbonImmutable;
use Illuminate\Database\Query\Builder;
use Illuminate\Database\Query\JoinClause;
use Illuminate\Support\Facades\Crypt;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Storage;
use Illuminate\Support\Str;
use Throwable;

final class V2AdminCatalogReadService
{
    private const DEFAULT_LIMIT = 20;

    private const MAX_LIMIT = 100;

    private const PRIZE_STATUS_GROUPS = [
        'stored' => 'selection_pending',
        'exchange_processing' => 'point_exchange',
        'converted' => 'point_exchange',
        'shipping_requested' => 'shipping',
        'packing' => 'shipping',
        'shipped' => 'shipping',
        'delivered' => 'shipping',
        'return_requested' => 'shipping',
        'returned' => 'shipping',
        'expired' => 'expired',
        'hold' => 'hold',
        'canceled' => 'canceled',
    ];

    public function __construct(
        private readonly V2AdminFreshMfaAuthorizer $authorizer,
        private readonly V2CatalogMasterMutationService $mutations
    ) {
    }

    /** @param array<string, mixed> $filters */
    public function categories(
        V2AdminAuthorizationContext $context,
        array $filters
    ): array {
        $this->authorize($context);

        return $this->masterList(
            'categories',
            'catalog_categories',
            $filters,
            ['sort_order', 'name', 'code'],
            'sort_order',
            fn (object $row): array => $this->mapCategory($row)
        );
    }

    public function category(
        V2AdminAuthorizationContext $context,
        string $publicId
    ): array {
        $this->authorize($context);

        return ['data' => $this->mapCategory(
            $this->find('catalog_categories', $publicId)
        )];
    }

    /** @param array<string, mixed> $filters */
    public function tags(
        V2AdminAuthorizationContext $context,
        array $filters
    ): array {
        $this->authorize($context);

        return $this->masterList(
            'tags',
            'catalog_tags',
            $filters,
            ['sort_order', 'name', 'code'],
            'sort_order',
            fn (object $row): array => $this->mapTag($row)
        );
    }

    public function tag(
        V2AdminAuthorizationContext $context,
        string $publicId
    ): array {
        $this->authorize($context);

        return ['data' => $this->mapTag(
            $this->find('catalog_tags', $publicId)
        )];
    }

    /** @param array<string, mixed> $filters */
    public function ranks(
        V2AdminAuthorizationContext $context,
        array $filters
    ): array {
        $this->authorize($context);
        $status = $this->enum(
            $filters,
            'status',
            ['active', 'inactive', 'all'],
            'active'
        );
        $sort = $this->enum(
            $filters,
            'sort',
            ['display_order', 'rank_name', 'created_at'],
            'display_order'
        );
        $direction = $this->enum($filters, 'direction', ['asc', 'desc'], 'asc');
        $sortColumns = [
            'display_order' => 'current.display_order',
            'rank_name' => 'current.rank_name',
            'created_at' => 'master.created_at',
        ];
        $query = DB::table('catalog_rank_masters as master')
            ->join(
                'catalog_rank_master_revisions as current',
                'current.id',
                '=',
                'master.current_revision_id'
            )
            ->select('master.*', 'current.display_order', 'current.rank_name');
        if ($status !== 'all') {
            $query->where('master.status', $status);
        }
        $this->applySearch($query, $filters, ['current.rank_name']);

        return $this->paginate(
            'ranks',
            $query,
            $filters,
            $sortColumns[$sort],
            'master.public_id',
            $sort,
            $direction,
            $this->limit($filters),
            fn (object $row): array => $this->mapRankMaster($row),
            $sort === 'rank_name' ? 'rank_name' : ($sort === 'display_order'
                ? 'display_order'
                : 'created_at')
        );
    }

    public function rank(
        V2AdminAuthorizationContext $context,
        string $publicId
    ): array {
        $this->authorize($context);

        return ['data' => $this->mapRankMaster(
            $this->find('catalog_rank_masters', $publicId)
        )];
    }

    public function gachaRanks(
        V2AdminAuthorizationContext $context,
        string $gachaPublicId
    ): array {
        $this->authorize($context);
        $gacha = $this->find('catalog_gachas', $gachaPublicId);
        $revisionReference = $gacha->gacha_type === 'standard' ? 'master.current_revision_id' : DB::raw(
            'COALESCE((SELECT relation.published_rank_revision_id FROM catalog_gacha_version_prizes relation '.
            'JOIN catalog_gacha_versions version ON version.id = relation.gacha_version_id '.
            'WHERE relation.gacha_rank_id = gacha_rank.id AND version.status = \'published\' '.
            'ORDER BY version.version_number DESC LIMIT 1), gacha_rank.preferred_rank_revision_id, master.current_revision_id)'
        );
        $rows = DB::table('catalog_rank_masters as master')
            ->leftJoin('catalog_gacha_ranks as gacha_rank', function (JoinClause $join) use ($gacha): void {
                $join->on('gacha_rank.rank_master_id', '=', 'master.id')
                    ->where('gacha_rank.gacha_id', '=', $gacha->id);
            })
            ->join(
                'catalog_rank_master_revisions as revision',
                'revision.id',
                '=',
                $revisionReference
            )
            ->leftJoin(
                'catalog_gacha_rank_video_revisions as video_revision',
                'video_revision.id',
                '=',
                'gacha_rank.current_video_revision_id'
            )
            ->leftJoin(
                'catalog_presentation_assets as video_asset',
                'video_asset.id',
                '=',
                'video_revision.video_asset_id'
            )
            ->where('master.status', 'active')
            ->orderBy('revision.display_order')
            ->orderBy('master.public_id')
            ->get([
                'master.*',
                'revision.id as current_revision_id',
                'gacha_rank.id as gacha_rank_internal_id',
                'gacha_rank.public_id as gacha_rank_public_id',
                'gacha_rank.revision as gacha_rank_revision',
                'video_revision.id as video_revision_id',
                'video_revision.revision_number as video_revision_number',
                'video_asset.public_id as video_asset_public_id',
                'video_asset.mime_type as video_asset_mime_type',
                'video_asset.alt_text as video_asset_alt_text',
                'video_asset.public_path as video_asset_public_path',
            ]);
        $videos = app(V2RankVideoService::class);
        $sets = $videos->load($rows->pluck('video_revision_id')->all());

        return [
            'items' => $rows->map(function (object $row) use ($videos, $sets, $gacha): array {
                $prizeExists = $row->gacha_rank_internal_id !== null
                    && DB::table('catalog_prizes')
                        ->where('gacha_rank_id', $row->gacha_rank_internal_id)
                        ->exists();

                return [
                    'rank' => $this->mapRankMaster($row),
                    'gacha_rank_id' => $row->gacha_rank_public_id,
                    'videos' => $videos->admin($sets[$row->video_revision_id] ?? []),
                    'gacha_rank_revision' => $row->gacha_rank_revision === null
                        ? null
                        : (int) $row->gacha_rank_revision,
                    'video_revision_number' => $row->video_revision_number === null
                        ? null
                        : (int) $row->video_revision_number,
                    'current_video' => $row->video_asset_public_id === null ? null : [
                        'id' => $row->video_asset_public_id,
                        'path' => $row->video_asset_public_path,
                        'mime_type' => $row->video_asset_mime_type,
                        'alt_text' => $row->video_asset_alt_text,
                    ],
                    'can_unset_video' => ! $prizeExists && ($gacha->gacha_type === 'standard' || $gacha->first_published_at === null),
                ];
            })->all(),
        ];
    }

    public function composition(V2AdminAuthorizationContext $context, string $identifier, bool $copy = false): array
    {
        $this->authorize($context);

        return ['data' => app(V2GachaCopyService::class)->projection($identifier, $copy)];
    }

    public function gachas(
        V2AdminAuthorizationContext $context,
        array $filters
    ): array {
        $this->authorize($context);
        $sort = $this->enum($filters, 'sort', ['created_at', 'code', 'state'], 'created_at');
        $direction = $this->enum($filters, 'direction', ['asc', 'desc'], 'desc');
        $columns = [
            'created_at' => 'gacha.created_at',
            'code' => 'gacha.code',
            'state' => 'gacha.state',
        ];
        $query = DB::table('catalog_gachas as gacha')
            ->where('gacha.gacha_type', '<>', 'game')
            ->leftJoin('catalog_categories as category', 'category.id', '=', 'gacha.category_id')
            ->select([
                'gacha.*',
                'category.public_id as category_public_id',
                'category.code as category_code',
                'category.display_name as category_name',
            ]);
        $this->applySearch($query, $filters, [
            'gacha.code',
            'gacha.slug',
            'category.code',
            'category.display_name',
        ]);
        $state = $this->enum(
            $filters,
            'state',
            ['all', 'draft', 'active', 'disabled'],
            'all'
        );
        if ($state !== 'all') {
            $query->where('gacha.state', $state);
        }
        $type = $this->enum($filters, 'gacha_type', ['all', 'standard', 'login_daily', 'signup_once'], 'all');
        if ($type !== 'all') {
            $query->where('gacha.gacha_type', $type);
        }
        $managementStatuses = $this->enumList(
            $filters,
            'management_status',
            ['draft', 'published', 'sales_paused', 'unpublished']
        );
        if ($managementStatuses !== null) {
            $query->whereIn('gacha.management_status', $managementStatuses);
        }
        $archive = $this->enum(
            $filters,
            'archive',
            ['all', 'active', 'archived'],
            'all'
        );
        if ($archive === 'active') {
            $query->whereNull('gacha.archived_at');
        } elseif ($archive === 'archived') {
            $query->whereNotNull('gacha.archived_at');
        }

        return $this->paginate(
            'gachas',
            $query,
            $filters,
            $columns[$sort],
            'gacha.public_id',
            $sort,
            $direction,
            $this->limit($filters),
            fn (object $row): array => $this->mapGacha($row)
        );
    }

    public function gacha(
        V2AdminAuthorizationContext $context,
        string $publicId
    ): array {
        $this->authorize($context);
        $row = DB::table('catalog_gachas as gacha')
            ->where('gacha.gacha_type', '<>', 'game')
            ->leftJoin('catalog_categories as category', 'category.id', '=', 'gacha.category_id')
            ->where(function (Builder $query) use ($publicId): void {
                $query->where('gacha.public_code', $publicId);
                if (Str::isUuid($publicId)) {
                    $query->orWhere('gacha.public_id', $publicId);
                }
            })
            ->select([
                'gacha.*',
                'category.public_id as category_public_id',
                'category.code as category_code',
                'category.display_name as category_name',
            ])->first();
        if ($row === null) {
            throw $this->notFound();
        }

        return ['data' => $this->mapGacha($row)];
    }

    /** @return array{content: string, mime_type: string} */
    public function presentationAssetContent(
        V2AdminAuthorizationContext $context,
        string $publicId
    ): array {
        $this->authorize($context);
        $asset = $this->find('catalog_presentation_assets', $publicId);
        if (! in_array($asset->media_type, ['image', 'video'], true)
            || ! (bool) $asset->is_public) {
            throw $this->notFound();
        }
        $content = Storage::disk(config('filesystems.default'))
            ->get($asset->storage_identifier);

        return ['content' => $content, 'mime_type' => $asset->mime_type];
    }

    /** @param array<string, mixed> $filters */
    public function gachaUsageHistory(
        V2AdminAuthorizationContext $context,
        string $gachaPublicId,
        array $filters
    ): array {
        $this->authorize($context);
        $gacha = $this->find('catalog_gachas', $gachaPublicId);
        $query = DB::table('draw_requests as request')
            ->join(
                'catalog_gacha_versions as version',
                'version.id',
                '=',
                'request.gacha_version_id'
            )
            ->join('users as user', 'user.id', '=', 'request.user_id')
            ->where('version.gacha_id', $gacha->id)
            ->where('request.status', 'completed')
            ->where('request.is_qa_draw', false)
            ->select([
                'request.public_id',
                'request.completed_at',
                'request.executed_count',
                'user.public_id as user_public_id',
                'user.display_name as user_display_name',
                DB::raw(<<<'SQL'
                    COALESCE((
                        SELECT jsonb_object_agg(status_count.status, status_count.total)
                        FROM (
                            SELECT ownership.status, COUNT(*)::integer AS total
                            FROM draw_results AS result
                            JOIN user_prizes AS ownership
                              ON ownership.draw_result_id = result.id
                            WHERE result.draw_request_id = request.id
                            GROUP BY ownership.status
                        ) AS status_count
                    ), '{}'::jsonb) AS prize_status_counts
                    SQL),
            ]);
        $page = $this->paginate(
            'gacha_usage_history:'.$gachaPublicId,
            $query,
            $filters,
            'request.completed_at',
            'request.public_id',
            'completed_at',
            'desc',
            $this->limit($filters),
            fn (object $row): array => [
                'id' => (string) $row->public_id,
                'user' => [
                    'id' => (string) $row->user_public_id,
                    'display_name' => $row->user_display_name === null
                        ? null
                        : (string) $row->user_display_name,
                ],
                'executed_count' => (int) $row->executed_count,
                'status_summary' => $this->statusSummary($row->prize_status_counts),
                'used_at' => $this->timestamp($row->completed_at),
            ]
        );

        return [
            'gacha_id' => $gachaPublicId,
            ...$page,
            'request_id' => $context->requestId,
        ];
    }

    public function gachaUsageHistoryDetail(
        V2AdminAuthorizationContext $context,
        string $gachaPublicId,
        string $drawRequestPublicId
    ): array {
        $this->authorize($context);
        $this->assertUuid($gachaPublicId);
        $this->assertUuid($drawRequestPublicId);
        $request = DB::table('draw_requests as request')
            ->join(
                'catalog_gacha_versions as version',
                'version.id',
                '=',
                'request.gacha_version_id'
            )
            ->join('catalog_gachas as gacha', 'gacha.id', '=', 'version.gacha_id')
            ->join('users as user', 'user.id', '=', 'request.user_id')
            ->where('gacha.public_id', $gachaPublicId)
            ->where('request.public_id', $drawRequestPublicId)
            ->where('request.status', 'completed')
            ->where('request.is_qa_draw', false)
            ->select([
                'request.id as internal_request_id',
                'request.public_id',
                'request.executed_count',
                'request.point_cost_total',
                'request.completed_at',
                'gacha.public_id as gacha_public_id',
                'version.public_id as version_public_id',
                'version.title as gacha_title',
                'user.public_id as user_public_id',
                'user.display_name as user_display_name',
            ])
            ->first();
        if ($request === null) {
            throw $this->notFound();
        }
        $prizes = DB::table('draw_results as result')
            ->join('user_prizes as ownership', 'ownership.draw_result_id', '=', 'result.id')
            ->where('result.draw_request_id', $request->internal_request_id)
            ->where('result.result_type', 'prize')
            ->where('result.is_qa_draw', false)
            ->orderBy('result.request_sequence')
            ->select([
                'result.public_id as draw_result_public_id',
                'result.request_sequence',
                'result.display_snapshot',
                'ownership.status',
                'ownership.exchange_point_snapshot',
                'ownership.updated_at as status_updated_at',
            ])
            ->get()
            ->map(fn (object $row): array => $this->mapUsageHistoryPrize($row))
            ->values()
            ->all();

        return [
            'data' => [
                'id' => (string) $request->public_id,
                'gacha' => [
                    'id' => (string) $request->gacha_public_id,
                    'version_id' => (string) $request->version_public_id,
                    'title' => (string) $request->gacha_title,
                ],
                'user' => [
                    'id' => (string) $request->user_public_id,
                    'display_name' => $request->user_display_name === null
                        ? null
                        : (string) $request->user_display_name,
                ],
                'executed_count' => (int) $request->executed_count,
                'consumed_points' => (int) $request->point_cost_total,
                'used_at' => $this->timestamp($request->completed_at),
                'status_summary' => $this->statusSummaryFromPrizes($prizes),
                'prizes' => $prizes,
            ],
            'request_id' => $context->requestId,
        ];
    }

    /** @param array<string, mixed> $filters */
    public function gachaVersions(
        V2AdminAuthorizationContext $context,
        string $gachaPublicId,
        array $filters
    ): array {
        $this->authorize($context);
        $gacha = $this->find('catalog_gachas', $gachaPublicId);
        $direction = $this->enum($filters, 'direction', ['asc', 'desc'], 'desc');
        $status = $this->enum(
            $filters,
            'status',
            ['all', 'draft', 'published'],
            'all'
        );
        $archive = $this->enum(
            $filters,
            'archive',
            ['all', 'active', 'archived'],
            'all'
        );
        $query = DB::table('catalog_gacha_versions as version')
            ->where('version.gacha_id', $gacha->id)
            ->select('version.*');
        $this->applySearch($query, $filters, [
            'version.title',
            'version.description',
            'version.notices',
        ]);
        if ($status !== 'all') {
            $query->where('version.status', $status);
        }
        if ($archive === 'active') {
            $query->whereNull('version.archived_at');
        } elseif ($archive === 'archived') {
            $query->whereNotNull('version.archived_at');
        }

        return $this->paginate(
            'gacha_versions:'.$gachaPublicId,
            $query,
            $filters,
            'version.version_number',
            'version.public_id',
            'version_number',
            $direction,
            $this->limit($filters),
            fn (object $row): array => $this->mapGachaVersion($row)
        );
    }

    public function gachaVersion(
        V2AdminAuthorizationContext $context,
        string $gachaPublicId,
        string $versionPublicId
    ): array {
        $this->authorize($context);
        $gacha = $this->find('catalog_gachas', $gachaPublicId);
        $version = $this->find('catalog_gacha_versions', $versionPublicId);
        if ((int) $version->gacha_id !== (int) $gacha->id) {
            throw $this->notFound();
        }

        return ['data' => $this->mapGachaVersion($version)];
    }

    public function gachaVersionRanks(
        V2AdminAuthorizationContext $context,
        string $gachaPublicId,
        string $versionPublicId
    ): array {
        $this->authorize($context);
        [, $version] = $this->gachaVersionParent(
            $gachaPublicId,
            $versionPublicId
        );
        $rows = DB::table('catalog_gacha_version_ranks as relation')
            ->join('catalog_ranks as rank', 'rank.id', '=', 'relation.rank_id')
            ->where('relation.gacha_version_id', $version->id)
            ->orderBy('relation.sort_order')
            ->orderBy('rank.public_id')
            ->get([
                'rank.*',
                'relation.sort_order as version_sort_order',
            ]);
        $assetsByRank = DB::table('catalog_rank_assets as relation')
            ->join(
                'catalog_presentation_assets as asset',
                'id',
                '=',
                'relation.presentation_asset_id'
            )
            ->whereIn('relation.rank_id', $rows->pluck('id'))
            ->whereIn('relation.usage_type', ['image', 'video'])
            ->get([
                'relation.rank_id',
                'relation.usage_type',
                'asset.public_id',
                'asset.media_type',
                'asset.mime_type',
                'asset.alt_text',
                'asset.public_path',
                'asset.is_public',
            ])->groupBy('rank_id');

        return [
            'items' => $rows->map(
                fn (object $row): array => $this->mapRank(
                    $row,
                    $assetsByRank->get($row->id, collect())
                )
            )->all(),
            'version_revision' => (int) $version->revision,
        ];
    }

    public function gachaVersionPrizes(
        V2AdminAuthorizationContext $context,
        string $gachaPublicId,
        string $versionPublicId
    ): array {
        $this->authorize($context);
        [$gacha, $version] = $this->gachaVersionParent(
            $gachaPublicId,
            $versionPublicId
        );
        $useCurrentPresentation = (int) ($gacha->published_version_id ?? 0)
            === (int) $version->id;
        $rows = DB::table('catalog_gacha_version_prizes as relation')
            ->leftJoin('catalog_gacha_version_prize_display as correction', 'correction.gacha_version_prize_id', '=', 'relation.id')
            ->join('catalog_prizes as prize', 'prize.id', '=', 'relation.prize_id')
            ->leftJoin('catalog_ranks as rank', 'rank.id', '=', 'relation.rank_id')
            ->leftJoin(
                'catalog_gacha_ranks as gacha_rank',
                'gacha_rank.id',
                '=',
                'relation.gacha_rank_id'
            )
            ->leftJoin(
                'catalog_rank_masters as rank_master',
                'rank_master.id',
                '=',
                'gacha_rank.rank_master_id'
            )
            ->leftJoin(
                'catalog_rank_master_revisions as rank_revision',
                'rank_revision.id',
                '=',
                $this->effectiveRankRevisionReference()
            )
            ->leftJoin(
                'catalog_presentation_assets as asset',
                'asset.id',
                '=',
                'relation.presentation_asset_id'
            )
            ->leftJoin(
                'catalog_presentation_assets as current_asset',
                'current_asset.id',
                '=',
                'prize.presentation_asset_id'
            )
            ->leftJoin(
                'prize_inventories as inventory',
                'inventory.gacha_version_prize_id',
                '=',
                'relation.id'
            )
            ->where('relation.gacha_version_id', $version->id)
            ->orderBy('relation.sort_order')
            ->orderBy('prize.public_id')
            ->get([
                'prize.public_id',
                'prize.code',
                'prize.external_id',
                'relation.display_name', 'relation.display_name as registered_name', 'relation.exchange_only as version_exchange_only', 'correction.grade_label',
                'correction.display_name as corrected_name', 'correction.revision as display_revision',
                'prize.display_name as current_display_name',
                'relation.description',
                'relation.display_price',
                'relation.exchange_points',
                'relation.shipping_only',
                'relation.cost_price',
                'relation.is_visible',
                'prize.revision',
                'prize.archived_at',
                'prize.created_at',
                'prize.updated_at',
                DB::raw('COALESCE(rank_master.public_id, rank.public_id) as rank_public_id'),
                'relation.rank_code as rank_code',
                DB::raw(
                    'COALESCE(rank_revision.rank_name, relation.rank_display_name) as rank_name'
                ),
                DB::raw(
                    'COALESCE(rank_revision.display_order, relation.rank_sort_order) as rank_sort_order'
                ),
                'asset.public_id as asset_public_id',
                'asset.public_path as asset_public_path',
                'asset.media_type as asset_media_type',
                'asset.mime_type as asset_mime_type',
                'asset.alt_text as asset_alt_text',
                'asset.is_public as asset_is_public',
                'current_asset.public_id as current_asset_public_id',
                'current_asset.public_path as current_asset_public_path',
                'current_asset.media_type as current_asset_media_type',
                'current_asset.mime_type as current_asset_mime_type',
                'current_asset.alt_text as current_asset_alt_text',
                'current_asset.is_public as current_asset_is_public',
                'relation.initial_inventory',
                'relation.sort_order as version_sort_order',
                'inventory.total_quantity',
                'inventory.awarded_count',
                'inventory.available_quantity',
                'inventory.withdrawn_quantity',
                'inventory.lock_version as inventory_lock_version',
            ]);

        return [
            'items' => $rows->map(function (object $row) use (
                $useCurrentPresentation
            ): array {
                if ($useCurrentPresentation) {
                    $row->display_name = $row->current_display_name;
                    if ($row->current_asset_public_id !== null) {
                        $row->asset_public_id = $row->current_asset_public_id;
                        $row->asset_public_path = $row->current_asset_public_path;
                        $row->asset_media_type = $row->current_asset_media_type;
                        $row->asset_mime_type = $row->current_asset_mime_type;
                        $row->asset_alt_text = $row->current_asset_alt_text;
                        $row->asset_is_public = $row->current_asset_is_public;
                    }
                }
                $total = $row->total_quantity === null
                    ? (int) $row->initial_inventory
                    : (int) $row->total_quantity;
                $available = $row->available_quantity === null
                    ? $total
                    : (int) $row->available_quantity;

                return [
                    ...$this->mapPrize($row),
                    'registered_name' => $row->registered_name,
                    'display_name' => $row->corrected_name,
                    'grade_label' => $row->version_exchange_only ? null : $row->grade_label,
                    'exchange_only' => (bool) $row->version_exchange_only,
                    'display_revision' => (int) ($row->display_revision ?? 0),
                    'cost_price' => (int) $row->cost_price,
                    'total_inventory' => $total,
                    'available_inventory' => $available,
                    'awarded_inventory' => (int) ($row->awarded_count ?? 0),
                    'withdrawn_inventory' => (int) ($row->withdrawn_quantity ?? 0),
                    'inventory_revision' => (int) ($row->inventory_lock_version ?? 0),
                    'version_sort_order' => (int) $row->version_sort_order,
                ];
            })->all(),
            'version_revision' => (int) $version->revision,
        ];
    }

    /** @param array<string, mixed> $filters */
    public function probabilityVersions(
        V2AdminAuthorizationContext $context,
        string $gachaPublicId,
        string $gachaVersionPublicId,
        array $filters
    ): array {
        $this->authorize($context);
        $gacha = $this->find('catalog_gachas', $gachaPublicId);
        $gachaVersion = $this->find(
            'catalog_gacha_versions',
            $gachaVersionPublicId
        );
        if ((int) $gachaVersion->gacha_id !== (int) $gacha->id) {
            throw $this->notFound();
        }
        $direction = $this->enum($filters, 'direction', ['asc', 'desc'], 'desc');
        $status = $this->enum(
            $filters,
            'status',
            ['all', 'draft', 'published'],
            'all'
        );
        $archive = $this->enum(
            $filters,
            'archive',
            ['all', 'active', 'archived'],
            'all'
        );
        $query = DB::table('catalog_probability_versions as version')
            ->where('version.gacha_version_id', $gachaVersion->id)
            ->select('version.*');
        if ($status !== 'all') {
            $query->where('version.status', $status);
        }
        if ($archive === 'active') {
            $query->whereNull('version.archived_at');
        } elseif ($archive === 'archived') {
            $query->whereNotNull('version.archived_at');
        }

        return $this->paginate(
            'probability_versions:'.$gachaVersionPublicId,
            $query,
            $filters,
            'version.version_number',
            'version.public_id',
            'version_number',
            $direction,
            $this->limit($filters),
            fn (object $row): array =>
                $this->mutations->mapProbabilityVersion($row)
        );
    }

    public function probabilityVersion(
        V2AdminAuthorizationContext $context,
        string $gachaPublicId,
        string $gachaVersionPublicId,
        string $probabilityVersionPublicId
    ): array {
        $this->authorize($context);
        $gacha = $this->find('catalog_gachas', $gachaPublicId);
        $gachaVersion = $this->find(
            'catalog_gacha_versions',
            $gachaVersionPublicId
        );
        $probabilityVersion = $this->find(
            'catalog_probability_versions',
            $probabilityVersionPublicId
        );
        if (
            (int) $gachaVersion->gacha_id !== (int) $gacha->id
            || (int) $probabilityVersion->gacha_version_id
                !== (int) $gachaVersion->id
        ) {
            throw $this->notFound();
        }

        return [
            'data' => $this->mutations->mapProbabilityVersion($probabilityVersion),
        ];
    }

    /** @param array<string, mixed> $filters */
    public function publishedProbabilityCandidates(
        V2AdminAuthorizationContext $context,
        string $gachaPublicId,
        string $gachaVersionPublicId,
        array $filters
    ): array {
        $this->authorize($context);
        $gacha = $this->find('catalog_gachas', $gachaPublicId);
        $gachaVersion = $this->find(
            'catalog_gacha_versions',
            $gachaVersionPublicId
        );
        if ((int) $gachaVersion->gacha_id !== (int) $gacha->id) {
            throw $this->notFound();
        }
        $direction = $this->enum($filters, 'direction', ['asc', 'desc'], 'desc');
        $query = DB::table('catalog_probability_versions as version')
            ->where('version.gacha_version_id', $gachaVersion->id)
            ->where('version.status', 'published')
            ->whereNull('version.archived_at')
            ->select('version.*');

        return $this->paginate(
            'published_probability_candidates:'.$gachaVersionPublicId,
            $query,
            $filters,
            'version.version_number',
            'version.public_id',
            'version_number',
            $direction,
            $this->limit($filters),
            fn (object $row): array =>
                $this->mutations->mapPublishedProbabilityCandidate($row)
        );
    }

    public function gachaProbabilitySelection(
        V2AdminAuthorizationContext $context,
        string $gachaPublicId,
        string $gachaVersionPublicId
    ): array {
        $this->authorize($context);
        $gacha = $this->find('catalog_gachas', $gachaPublicId);
        $gachaVersion = $this->find(
            'catalog_gacha_versions',
            $gachaVersionPublicId
        );
        if ((int) $gachaVersion->gacha_id !== (int) $gacha->id) {
            throw $this->notFound();
        }
        $selected = $gachaVersion->published_probability_version_id === null
            ? null
            : DB::table('catalog_probability_versions')
                ->where('id', $gachaVersion->published_probability_version_id)
                ->firstOrFail();

        return [
            'data' => [
                'gacha_version_id' => $gachaVersion->public_id,
                'gacha_version_revision' => (int) $gachaVersion->revision,
                'selected_probability' => $selected === null
                    ? null
                    : $this->mutations->mapPublishedProbabilityCandidate($selected),
            ],
        ];
    }

    public function gachaPublishState(
        V2AdminAuthorizationContext $context,
        string $gachaPublicId
    ): array {
        $this->authorize($context);
        $gacha = $this->find('catalog_gachas', $gachaPublicId);
        $version = $gacha->published_version_id === null
            ? null
            : DB::table('catalog_gacha_versions')
                ->where('id', $gacha->published_version_id)
                ->firstOrFail();
        $probability = $version?->published_probability_version_id === null
            ? null
            : DB::table('catalog_probability_versions')
                ->where('id', $version->published_probability_version_id)
                ->firstOrFail();
        $state = $gacha->active_draw_state_id === null
            ? null
            : DB::table('gacha_draw_states')
                ->where('id', $gacha->active_draw_state_id)
                ->firstOrFail();
        $schedule = DB::table('catalog_gacha_publish_schedules as schedule')
            ->join(
                'catalog_gacha_versions as version',
                'version.id',
                '=',
                'schedule.gacha_version_id'
            )
            ->join(
                'catalog_probability_versions as probability',
                'probability.id',
                '=',
                'schedule.probability_version_id'
            )
            ->where('schedule.gacha_id', $gacha->id)
            ->orderByDesc('schedule.id')
            ->first($this->publishScheduleColumns());

        return [
            'data' => [
                'gacha_id' => $gacha->public_id,
                'gacha_revision' => (int) $gacha->revision,
                'current_published_version' => $version === null
                    ? null
                    : [
                        'id' => $version->public_id,
                        'version_number' => (int) $version->version_number,
                        'status' => $version->status,
                        'published_at' => $version->published_at,
                    ],
                'selected_probability' => $probability === null
                    ? null
                    : [
                        'id' => $probability->public_id,
                        'snapshot_sha256' => $probability->snapshot_sha256,
                    ],
                'draw_state' => $state === null
                    ? null
                    : [
                        'status' => $state->status,
                        'sold_count' => (int) $state->sold_count,
                        'total_count' => $state->total_count === null ? null : (int) $state->total_count,
                    ],
                'publish_schedule' => $schedule === null
                    ? null
                    : $this->mapPublishSchedule(
                        $schedule,
                        (int) $gacha->revision
                    ),
            ],
        ];
    }

    public function gachaSalesState(
        V2AdminAuthorizationContext $context,
        string $gachaPublicId
    ): array {
        $this->authorize($context);
        $gacha = $this->find('catalog_gachas', $gachaPublicId);

        return [
            'data' => $this->mutations->mapGachaSalesState(
                $gacha,
                $context->requestId
            ),
        ];
    }

    public function gachaUnpublishState(
        V2AdminAuthorizationContext $context,
        string $gachaPublicId
    ): array {
        $this->authorize($context);
        $gacha = $this->find('catalog_gachas', $gachaPublicId);

        return [
            'data' => $this->mutations->mapGachaUnpublishState(
                $gacha,
                $context->requestId
            ),
        ];
    }

    public function gachaPublishSchedule(
        V2AdminAuthorizationContext $context,
        string $gachaPublicId,
        string $gachaVersionPublicId
    ): array {
        $this->authorize($context);
        $gacha = $this->find('catalog_gachas', $gachaPublicId);
        $version = $this->find(
            'catalog_gacha_versions',
            $gachaVersionPublicId
        );
        if ((int) $version->gacha_id !== (int) $gacha->id) {
            throw $this->notFound();
        }
        $schedule = DB::table('catalog_gacha_publish_schedules as schedule')
            ->join(
                'catalog_gacha_versions as version',
                'version.id',
                '=',
                'schedule.gacha_version_id'
            )
            ->join(
                'catalog_probability_versions as probability',
                'probability.id',
                '=',
                'schedule.probability_version_id'
            )
            ->where('schedule.gacha_version_id', $version->id)
            ->orderByDesc('schedule.id')
            ->first($this->publishScheduleColumns());

        return [
            'data' => $schedule === null
                ? null
                : $this->mapPublishSchedule(
                    $schedule,
                    (int) $gacha->revision
                ),
        ];
    }

    /** @return list<string> */
    private function publishScheduleColumns(): array
    {
        return [
            'schedule.public_id',
            'schedule.status',
            'schedule.scheduled_for',
            'schedule.next_attempt_at',
            'schedule.attempts',
            'schedule.failure_code',
            'schedule.revision',
            'schedule.expected_gacha_revision',
            'schedule.expected_version_revision',
            'schedule.started_at',
            'schedule.completed_at',
            'schedule.cancelled_at',
            'schedule.failed_at',
            'schedule.request_id',
            'version.public_id as gacha_version_public_id',
            'version.revision as current_gacha_version_revision',
            'probability.public_id as probability_public_id',
            'probability.snapshot_sha256',
        ];
    }

    /** @return array<string, mixed> */
    private function mapPublishSchedule(
        object $schedule,
        int $currentGachaRevision
    ): array {
        return [
            'id' => $schedule->public_id,
            'status' => $schedule->status,
            'scheduled_for' => $schedule->scheduled_for,
            'next_attempt_at' => $schedule->next_attempt_at,
            'server_timezone' => 'UTC',
            'display_timezone' => (string) config('v2_catalog.timezone'),
            'gacha_version_id' => $schedule->gacha_version_public_id,
            'selected_probability' => [
                'id' => $schedule->probability_public_id,
                'snapshot_sha256' => $schedule->snapshot_sha256,
            ],
            'attempts' => (int) $schedule->attempts,
            'failure_code' => $schedule->failure_code,
            'revision' => (int) $schedule->revision,
            'gacha_revision' => $currentGachaRevision,
            'gacha_version_revision' =>
                (int) $schedule->current_gacha_version_revision,
            'started_at' => $schedule->started_at,
            'completed_at' => $schedule->completed_at,
            'cancelled_at' => $schedule->cancelled_at,
            'failed_at' => $schedule->failed_at,
            'request_id' => $schedule->request_id,
        ];
    }

    /** @param array<string, mixed> $filters */
    public function prizes(
        V2AdminAuthorizationContext $context,
        array $filters
    ): array {
        $this->authorize($context);
        $sort = $this->enum($filters, 'sort', ['name', 'code', 'rank'], 'name');
        $direction = $this->enum($filters, 'direction', ['asc', 'desc'], 'asc');
        $limit = $this->limit($filters);
        $columns = [
            'name' => 'prize.display_name',
            'code' => 'prize.code',
            'rank' => 'rank_revision.display_order',
        ];
        $query = DB::table('catalog_prizes as prize')
            ->join(
                'catalog_gacha_ranks as gacha_rank',
                'gacha_rank.id',
                '=',
                'prize.gacha_rank_id'
            )
            ->join(
                'catalog_rank_masters as rank_master',
                'rank_master.id',
                '=',
                'gacha_rank.rank_master_id'
            )
            ->join(
                'catalog_rank_master_revisions as rank_revision',
                'rank_revision.id',
                '=',
                $this->effectiveRankRevisionReference()
            )
            ->leftJoin(
                'catalog_presentation_assets as asset',
                'asset.id',
                '=',
                'prize.presentation_asset_id'
            )
            ->select([
                'prize.public_id',
                'prize.code',
                'prize.external_id',
                'prize.display_name',
                'prize.description',
                'prize.display_price',
                'prize.exchange_points',
                'prize.shipping_only',
                'prize.cost_price',
                'prize.is_visible',
                'prize.revision',
                'prize.archived_at',
                'prize.created_at',
                'prize.updated_at',
                'rank_master.public_id as rank_public_id',
                DB::raw('NULL::varchar as rank_code'),
                'rank_revision.rank_name',
                'rank_revision.display_order as rank_sort_order',
                'asset.public_id as asset_public_id',
                'asset.public_path as asset_public_path',
                'asset.media_type as asset_media_type',
                'asset.mime_type as asset_mime_type',
                'asset.alt_text as asset_alt_text',
                'asset.is_public as asset_is_public',
            ]);
        $this->applySearch($query, $filters, [
            'prize.code',
            'prize.display_name',
            'prize.description',
            'rank_revision.rank_name',
        ]);
        $this->applyVisibility($query, $filters, 'prize.is_visible');
        $rankId = $this->optionalUuid($filters, 'rank_id');
        if ($rankId !== null) {
            $query->where('rank_master.public_id', $rankId);
        }

        return $this->paginate(
            'prizes',
            $query,
            $filters,
            $columns[$sort],
            'prize.public_id',
            $sort,
            $direction,
            $limit,
            fn (object $row): array => $this->mapPrize($row),
            $sort === 'rank' ? 'rank_sort_order' : null
        );
    }

    public function prize(
        V2AdminAuthorizationContext $context,
        string $publicId
    ): array {
        $this->authorize($context);
        $this->assertUuid($publicId);
        $row = DB::table('catalog_prizes as prize')
            ->join(
                'catalog_gacha_ranks as gacha_rank',
                'gacha_rank.id',
                '=',
                'prize.gacha_rank_id'
            )
            ->join(
                'catalog_rank_masters as rank_master',
                'rank_master.id',
                '=',
                'gacha_rank.rank_master_id'
            )
            ->join(
                'catalog_rank_master_revisions as rank_revision',
                'rank_revision.id',
                '=',
                $this->effectiveRankRevisionReference()
            )
            ->leftJoin(
                'catalog_presentation_assets as asset',
                'asset.id',
                '=',
                'prize.presentation_asset_id'
            )
            ->where('prize.public_id', $publicId)
            ->select([
                'prize.public_id',
                'prize.code',
                'prize.external_id',
                'prize.display_name',
                'prize.description',
                'prize.display_price',
                'prize.exchange_points',
                'prize.shipping_only',
                'prize.cost_price',
                'prize.is_visible',
                'prize.revision',
                'prize.archived_at',
                'prize.created_at',
                'prize.updated_at',
                'rank_master.public_id as rank_public_id',
                DB::raw('NULL::varchar as rank_code'),
                'rank_revision.rank_name',
                'rank_revision.display_order as rank_sort_order',
                'asset.public_id as asset_public_id',
                'asset.public_path as asset_public_path',
                'asset.media_type as asset_media_type',
                'asset.mime_type as asset_mime_type',
                'asset.alt_text as asset_alt_text',
                'asset.is_public as asset_is_public',
            ])
            ->first();
        if ($row === null) {
            throw $this->notFound();
        }

        return ['data' => $this->mapPrize($row)];
    }

    /** @param array<string, mixed> $filters */
    public function assets(
        V2AdminAuthorizationContext $context,
        array $filters
    ): array {
        $this->authorize($context);
        $sort = $this->enum(
            $filters,
            'sort',
            ['created_at', 'media_type'],
            'created_at'
        );
        $direction = $this->enum(
            $filters,
            'direction',
            ['asc', 'desc'],
            'desc'
        );
        $limit = $this->limit($filters);
        $columns = [
            'created_at' => 'asset.created_at',
            'media_type' => 'asset.media_type',
        ];
        $query = DB::table('catalog_presentation_assets as asset')
            ->select([
                'asset.id',
                'asset.public_id',
                'asset.public_path',
                'asset.checksum_sha256',
                'asset.media_type',
                'asset.mime_type',
                'asset.byte_size',
                'asset.alt_text',
                'asset.is_public',
                'asset.revision',
                'asset.archived_at',
                'asset.created_at',
                'asset.updated_at',
            ]);
        $this->applySearch($query, $filters, [
            'asset.public_path',
            'asset.alt_text',
            'asset.mime_type',
        ]);
        $this->applyVisibility($query, $filters, 'asset.is_public');
        $mediaType = $this->enum(
            $filters,
            'media_type',
            ['all', 'image', 'video'],
            'all'
        );
        if ($mediaType !== 'all') {
            $query->where('asset.media_type', $mediaType);
        }

        return $this->paginate(
            'presentation-assets',
            $query,
            $filters,
            $columns[$sort],
            'asset.public_id',
            $sort,
            $direction,
            $limit,
            fn (object $row): array => $this->mapAsset($row)
        );
    }

    public function asset(
        V2AdminAuthorizationContext $context,
        string $publicId
    ): array {
        $this->authorize($context);

        return ['data' => $this->mapAsset(
            $this->find('catalog_presentation_assets', $publicId, [
                'id',
                'public_id',
                'public_path',
                'checksum_sha256',
                'media_type',
                'mime_type',
                'byte_size',
                'alt_text',
                'is_public',
                'revision',
                'archived_at',
                'created_at',
                'updated_at',
            ])
        )];
    }

    /** @param array<string, mixed> $filters */
    public function rankEffects(
        V2AdminAuthorizationContext $context,
        array $filters
    ): array {
        $this->authorize($context);
        $direction = $this->enum($filters, 'direction', ['asc', 'desc'], 'desc');
        $mediaType = $this->enum($filters, 'media_type', ['all', 'image', 'video'], 'all');
        $query = DB::table('catalog_presentation_assets as asset')
            ->join(
                'catalog_rank_effect_materials as material',
                'material.presentation_asset_id',
                '=',
                'asset.id'
            )
            ->whereIn('asset.media_type', ['image', 'video'])
            ->select([
                'asset.id',
                'asset.public_id',
                'asset.public_path',
                'asset.checksum_sha256',
                'asset.media_type',
                'asset.mime_type',
                'asset.byte_size',
                'asset.alt_text',
                'asset.is_public',
                'asset.is_default_rank_video',
                'asset.revision',
                'asset.archived_at',
                'asset.created_at',
                'asset.updated_at',
            ]);
        if ($mediaType !== 'all') {
            $query->where('asset.media_type', $mediaType);
        }
        $this->applySearch($query, $filters, ['asset.alt_text', 'asset.mime_type']);
        $this->applyVisibility($query, $filters, 'asset.is_public');

        return $this->paginate(
            'rank-effects',
            $query,
            $filters,
            'asset.created_at',
            'asset.public_id',
            'created_at',
            $direction,
            $this->limit($filters),
            fn (object $row): array => $this->mapRankEffect($row)
        );
    }

    public function rankEffect(
        V2AdminAuthorizationContext $context,
        string $publicId
    ): array {
        $this->authorize($context);

        $row = DB::table('catalog_presentation_assets as asset')
            ->join(
                'catalog_rank_effect_materials as material',
                'material.presentation_asset_id',
                '=',
                'asset.id'
            )
            ->where('asset.public_id', $publicId)
            ->first([
                'asset.id',
                'asset.public_id', 'asset.public_path', 'asset.checksum_sha256',
                'asset.media_type', 'asset.mime_type', 'asset.byte_size',
                'asset.alt_text', 'asset.is_public', 'asset.revision',
                'asset.is_default_rank_video',
                'asset.archived_at', 'asset.created_at', 'asset.updated_at',
            ]);
        if ($row === null) {
            throw $this->notFound();
        }

        return ['data' => $this->mapRankEffect($row)];
    }

    private function authorize(V2AdminAuthorizationContext $context): void
    {
        $this->authorizer->authorizePermission(
            $context,
            V2Permission::ReadCatalog
        );
    }

    /** @return array{0: object, 1: object} */
    private function gachaVersionParent(
        string $gachaPublicId,
        string $versionPublicId
    ): array {
        $gacha = $this->find('catalog_gachas', $gachaPublicId);
        $version = $this->find('catalog_gacha_versions', $versionPublicId);
        if ((int) $version->gacha_id !== (int) $gacha->id) {
            throw $this->notFound();
        }

        return [$gacha, $version];
    }

    /**
     * @param array<string, mixed> $filters
     * @param list<string> $allowedSorts
     * @param callable(object): array<string, mixed> $map
     * @param callable(object): array<string, mixed> $map
     * @return array<string, mixed>
     */
    private function masterList(
        string $resource,
        string $table,
        array $filters,
        array $allowedSorts,
        string $defaultSort,
        callable $map
    ): array {
        $sort = $this->enum($filters, 'sort', $allowedSorts, $defaultSort);
        $direction = $this->enum($filters, 'direction', ['asc', 'desc'], 'asc');
        $columns = [
            'sort_order' => 'item.sort_order',
            'name' => 'item.display_name',
            'code' => 'item.code',
        ];
        $query = DB::table($table.' as item')->select('item.*');
        $searchColumns = [
            'item.code',
            'item.display_name',
        ];
        if ($table !== 'catalog_ranks') {
            $searchColumns[] = 'item.slug';
        }
        $this->applySearch($query, $filters, $searchColumns);
        $this->applyVisibility($query, $filters, 'item.is_visible');

        return $this->paginate(
            $resource,
            $query,
            $filters,
            $columns[$sort],
            'item.public_id',
            $sort,
            $direction,
            $this->limit($filters),
            $map
        );
    }

    /**
     * @param array<string, mixed> $filters
     * @param callable(object): array<string, mixed> $map
     * @return array<string, mixed>
     */
    private function paginate(
        string $resource,
        Builder $query,
        array $filters,
        string $sortColumn,
        string $publicIdColumn,
        string $sort,
        string $direction,
        int $limit,
        callable $map,
        ?string $cursorValueColumn = null
    ): array {
        $cursor = $this->optionalString($filters, 'cursor', 4096);
        if ($cursor !== null) {
            $decoded = $this->decodeCursor($cursor, $resource, $sort, $direction);
            $operator = $direction === 'asc' ? '>' : '<';
            $query->where(function (Builder $nested) use (
                $sortColumn,
                $publicIdColumn,
                $operator,
                $decoded
            ): void {
                $nested->where($sortColumn, $operator, $decoded['value'])
                    ->orWhere(function (Builder $same) use (
                        $sortColumn,
                        $publicIdColumn,
                        $operator,
                        $decoded
                    ): void {
                        $same->where($sortColumn, '=', $decoded['value'])
                            ->where(
                                $publicIdColumn,
                                $operator,
                                $decoded['public_id']
                            );
                    });
            });
        }
        $rows = $query
            ->orderBy($sortColumn, $direction)
            ->orderBy($publicIdColumn, $direction)
            ->limit($limit + 1)
            ->get();
        $hasNext = $rows->count() > $limit;
        $items = $rows->take($limit);
        $last = $items->last();

        return [
            'items' => $items->map($map)->values()->all(),
            'next_cursor' => $hasNext && $last !== null
                ? $this->encodeCursor(
                    $resource,
                    $sort,
                    $direction,
                    $last->{$cursorValueColumn
                        ?? (str_contains($sortColumn, '.')
                            ? substr($sortColumn, strrpos($sortColumn, '.') + 1)
                            : $sortColumn)},
                    $last->public_id
                )
                : null,
        ];
    }

    /** @param array<string, mixed> $filters */
    private function applySearch(
        Builder $query,
        array $filters,
        array $columns
    ): void {
        $search = $this->optionalString($filters, 'q', 100);
        if ($search === null) {
            return;
        }
        $query->where(function (Builder $nested) use ($columns, $search): void {
            foreach ($columns as $index => $column) {
                $method = $index === 0 ? 'where' : 'orWhere';
                $nested->{$method}($column, 'ilike', '%'.$search.'%');
            }
        });
    }

    /** @param array<string, mixed> $filters */
    private function applyVisibility(
        Builder $query,
        array $filters,
        string $column
    ): void {
        $visibility = $this->enum(
            $filters,
            'visibility',
            ['all', 'visible', 'hidden'],
            'all'
        );
        if ($visibility !== 'all') {
            $query->where($column, $visibility === 'visible');
        }
    }

    /** @param array<string, mixed> $filters */
    private function limit(array $filters): int
    {
        $value = $filters['limit'] ?? self::DEFAULT_LIMIT;
        if (
            is_string($value)
            && preg_match('/^[0-9]+$/', $value) === 1
        ) {
            $value = (int) $value;
        }
        if (! is_int($value) || $value < 1 || $value > self::MAX_LIMIT) {
            throw $this->invalidQuery();
        }

        return $value;
    }

    /**
     * @param array<string, mixed> $filters
     * @param list<string> $allowed
     */
    private function enum(
        array $filters,
        string $key,
        array $allowed,
        string $default
    ): string {
        $value = $filters[$key] ?? $default;
        if (! is_string($value) || ! in_array($value, $allowed, true)) {
            throw $this->invalidQuery();
        }

        return $value;
    }

    /** @param array<string, mixed> $filters @param list<string> $allowed @return list<string>|null */
    private function enumList(array $filters, string $key, array $allowed): ?array
    {
        $value = $this->optionalString($filters, $key, 128);
        if ($value === null) {
            return null;
        }
        $values = array_values(array_unique(explode(',', $value)));
        if ($values === [] || array_diff($values, $allowed) !== []) {
            throw $this->invalidQuery();
        }

        return $values;
    }

    /** @param array<string, mixed> $filters */
    private function optionalString(
        array $filters,
        string $key,
        int $maxLength
    ): ?string {
        $value = $filters[$key] ?? null;
        if ($value === null || $value === '') {
            return null;
        }
        if (! is_string($value) || mb_strlen($value) > $maxLength) {
            throw $this->invalidQuery();
        }

        return $value;
    }

    /** @param array<string, mixed> $filters */
    private function optionalUuid(array $filters, string $key): ?string
    {
        $value = $this->optionalString($filters, $key, 36);
        if ($value !== null && ! Str::isUuid($value)) {
            throw $this->invalidQuery();
        }

        return $value;
    }

    private function find(
        string $table,
        string $publicId,
        array $columns = ['*']
    ): object {
        $isGachaCode = $table === 'catalog_gachas'
            && preg_match('/\A[A-Za-z0-9]{11}\z/', $publicId) === 1;
        if (! $isGachaCode) {
            $this->assertUuid($publicId);
        }
        $row = DB::table($table)
            ->where($isGachaCode ? 'public_code' : 'public_id', $publicId)
            ->select($columns)
            ->first();
        if ($row === null) {
            throw $this->notFound();
        }

        return $row;
    }

    private function assertUuid(string $publicId): void
    {
        if (! Str::isUuid($publicId)) {
            throw $this->notFound();
        }
    }

    private function encodeCursor(
        string $resource,
        string $sort,
        string $direction,
        mixed $value,
        string $publicId
    ): string {
        return Crypt::encryptString(json_encode([
            'resource' => $resource,
            'sort' => $sort,
            'direction' => $direction,
            'value' => $value,
            'public_id' => $publicId,
        ], JSON_THROW_ON_ERROR));
    }

    /**
     * @return array{value: mixed, public_id: string}
     */
    private function decodeCursor(
        string $cursor,
        string $resource,
        string $sort,
        string $direction
    ): array {
        try {
            $decoded = json_decode(
                Crypt::decryptString($cursor),
                true,
                16,
                JSON_THROW_ON_ERROR
            );
        } catch (Throwable) {
            throw $this->invalidCursor();
        }
        if (
            ! is_array($decoded)
            || ($decoded['resource'] ?? null) !== $resource
            || ($decoded['sort'] ?? null) !== $sort
            || ($decoded['direction'] ?? null) !== $direction
            || ! array_key_exists('value', $decoded)
            || ! is_string($decoded['public_id'] ?? null)
            || ! Str::isUuid($decoded['public_id'])
            || (! is_string($decoded['value'])
                && ! is_int($decoded['value']))
        ) {
            throw $this->invalidCursor();
        }

        return [
            'value' => $decoded['value'],
            'public_id' => $decoded['public_id'],
        ];
    }

    /** @return array<string, mixed> */
    private function mapCategory(object $row): array
    {
        return [
            'id' => $row->public_id,
            'code' => $row->code,
            'slug' => $row->slug,
            'name' => $row->display_name,
            'description' => $row->description,
            'sort_order' => (int) $row->sort_order,
            'is_visible' => (bool) $row->is_visible,
            'is_archived' => $row->archived_at !== null,
            'revision' => (int) $row->revision,
            'archived_at' => $row->archived_at,
            'created_at' => $row->created_at,
            'updated_at' => $row->updated_at,
        ];
    }

    /** @return array<string, mixed> */
    private function mapTag(object $row): array
    {
        return [
            'id' => $row->public_id,
            'code' => $row->code,
            'slug' => $row->slug,
            'name' => $row->display_name,
            'sort_order' => (int) $row->sort_order,
            'is_visible' => (bool) $row->is_visible,
            'is_archived' => $row->archived_at !== null,
            'revision' => (int) $row->revision,
            'archived_at' => $row->archived_at,
            'created_at' => $row->created_at,
            'updated_at' => $row->updated_at,
        ];
    }

    /** @return array<string, mixed> */
    private function mapRank(object $row, iterable $rankAssets = []): array
    {
        $assets = collect($rankAssets)->keyBy('usage_type');

        return [
            'id' => $row->public_id,
            'code' => $row->code,
            'name' => $row->display_name,
            'description' => $row->description,
            'sort_order' => (int) ($row->version_sort_order ?? $row->sort_order),
            'image_asset' => $this->mapAssetReference($assets->get('image')),
            'video_asset' => $this->mapAssetReference($assets->get('video')),
            'is_visible' => (bool) $row->is_visible,
            'is_archived' => $row->archived_at !== null,
            'revision' => (int) $row->revision,
            'archived_at' => $row->archived_at,
            'created_at' => $row->created_at,
            'updated_at' => $row->updated_at,
        ];
    }

    /** @return array<string, mixed> */
    private function mapRankMaster(object $row): array
    {
        $current = DB::table('catalog_rank_master_revisions as revision')
            ->join(
                'catalog_presentation_assets as lineup_asset',
                'lineup_asset.id',
                '=',
                'revision.lineup_image_asset_id'
            )
            ->join(
                'catalog_presentation_assets as result_asset',
                'result_asset.id',
                '=',
                'revision.result_image_asset_id'
            )
            ->where('revision.id', $row->current_revision_id)
            ->first([
                'revision.*',
                'lineup_asset.public_id as lineup_public_id',
                'lineup_asset.public_path as lineup_public_path',
                'lineup_asset.mime_type as lineup_mime_type',
                'lineup_asset.alt_text as lineup_alt_text',
                'result_asset.public_id as result_public_id',
                'result_asset.public_path as result_public_path',
                'result_asset.mime_type as result_mime_type',
                'result_asset.alt_text as result_alt_text',
            ]);
        if ($current === null) {
            throw new \RuntimeException('Rank Master current Revision is unavailable.');
        }
        $hasPrizeUsage = DB::table('catalog_prizes as prize')
            ->join('catalog_gacha_ranks as gacha_rank', 'gacha_rank.id', '=', 'prize.gacha_rank_id')
            ->where('gacha_rank.rank_master_id', $row->id)
            ->exists();
        $hasPrizeUsage = $hasPrizeUsage || DB::scalar('SELECT game_rank_used(?,false)', [$row->id]);
        $usedByPublishedGacha = DB::table('catalog_gacha_ranks')
            ->where('rank_master_id', $row->id)
            ->whereNotNull('first_published_at')
            ->exists() || DB::scalar('SELECT game_rank_used(?,true)', [$row->id]);

        return [
            'id' => $row->public_id,
            'rank_name' => $current->rank_name,
            'lineup_image' => [
                'id' => $current->lineup_public_id,
                'path' => $current->lineup_public_path,
                'mime_type' => $current->lineup_mime_type,
                'alt_text' => $current->lineup_alt_text,
            ],
            'result_image' => [
                'id' => $current->result_public_id,
                'path' => $current->result_public_path,
                'mime_type' => $current->result_mime_type,
                'alt_text' => $current->result_alt_text,
            ],
            'show_total_stock' => (bool) $current->show_total_stock,
            'status' => $row->status,
            'display_order' => (int) $current->display_order,
            'revision_number' => (int) $current->revision_number,
            'revision' => (int) $row->revision,
            'has_usage' => $hasPrizeUsage || $usedByPublishedGacha,
            'used_by_published_gacha' => $usedByPublishedGacha,
            'created_at' => $row->created_at,
            'updated_at' => $row->updated_at,
        ];
    }

    /** @return array<string, mixed> */
    private function mapGacha(object $row): array
    {
        $publishedVersion = $row->published_version_id === null
            ? null
            : DB::table('catalog_gacha_versions')
                ->where('id', $row->published_version_id)
                ->first();
        $lastPublishedVersion = $publishedVersion;
        if ($lastPublishedVersion === null && $row->first_published_at !== null) {
            $lastPublishedVersion = DB::table('catalog_gacha_versions')
                ->where('gacha_id', $row->id)
                ->where('status', 'published')
                ->orderByDesc('version_number')
                ->first();
        }
        $beforeFirstPublication = $row->first_published_at === null
            && in_array((string) ($row->management_status ?? 'draft'), [
                'draft', 'scheduled',
            ], true);
        $currentVersion = ($beforeFirstPublication || $row->management_status === 'draft')
            ? DB::table('catalog_gacha_versions')
                ->where('gacha_id', $row->id)
                ->where('status', 'draft')
                ->whereNull('archived_at')
                ->orderByDesc('version_number')
                ->first() ?? $lastPublishedVersion
            : $lastPublishedVersion;
        $useCurrentPresentation = $currentVersion !== null
            && $lastPublishedVersion !== null
            && (int) $currentVersion->id === (int) $lastPublishedVersion->id
            && ! $beforeFirstPublication;
        $category = DB::table('catalog_categories')
            ->where(
                'id',
                $useCurrentPresentation
                    ? $row->category_id
                    : ($currentVersion?->category_id ?? $row->category_id)
            )
            ->first();
        $versionTags = $useCurrentPresentation || $currentVersion === null
            ? collect()
            : DB::table(
            'catalog_gacha_version_tags as relation'
        )->join('catalog_tags as tag', 'tag.id', '=', 'relation.tag_id')
            ->where('relation.gacha_version_id', $currentVersion->id)
            ->orderBy('tag.sort_order')->orderBy('tag.public_id')
            ->get(['tag.public_id', 'tag.code', 'tag.display_name']);
        $tags = ($versionTags->isNotEmpty() ? $versionTags : DB::table(
            'catalog_gacha_tags as relation'
        )->join('catalog_tags as tag', 'tag.id', '=', 'relation.tag_id')
            ->where('relation.gacha_id', $row->id)
            ->orderBy('tag.sort_order')->orderBy('tag.public_id')
            ->get(['tag.public_id', 'tag.code', 'tag.display_name']))
            ->map(fn (object $tag): array => [
                'id' => $tag->public_id,
                'code' => $tag->code,
                'name' => $tag->display_name,
            ])->all();
        $publicationStatus = match (true) {
            $row->archived_at !== null => 'unpublished',
            in_array($row->management_status ?? null, [
                'draft', 'scheduled', 'published', 'sales_paused', 'unpublished',
            ], true) => $row->management_status,
            default => 'draft',
        };

        return [
            'id' => $row->public_id,
            'public_code' => $row->public_code,
            'gacha_type' => $row->gacha_type,
            'code' => $row->code,
            'slug' => $row->slug,
            'state' => $row->state,
            'sold_count' => $row->active_draw_state_id === null
                ? 0
                : (int) DB::table('gacha_draw_states')
                    ->where('id', $row->active_draw_state_id)
                    ->value('sold_count'),
            'category' => $category === null ? null : [
                'id' => $category->public_id,
                'code' => $category->code,
                'name' => $category->display_name,
            ],
            'tags' => $tags,
            'published_version' => $publishedVersion === null ? null : [
                'id' => $publishedVersion->public_id,
                'version_number' => (int) $publishedVersion->version_number,
                'status' => $publishedVersion->status,
                'title' => $publishedVersion->title,
            ],
            'current_version' => $currentVersion === null
                ? null
                : $this->mapGachaCoreVersion(
                    $currentVersion,
                    $useCurrentPresentation ? $row : null
                ),
            'publication_status' => $publicationStatus,
            'first_published_at' => $row->first_published_at,
            'version_count' => DB::table('catalog_gacha_versions')
                ->where('gacha_id', $row->id)->count(),
            'has_draw_history' => DB::table('draw_requests as draw')
                ->join(
                    'gacha_draw_states as state',
                    'state.id',
                    '=',
                    'draw.gacha_draw_state_id'
                )
                ->where('state.gacha_id', $row->id)
                ->exists(),
            'is_archived' => $row->archived_at !== null,
            'revision' => (int) $row->revision,
            'archived_at' => $row->archived_at,
            'created_at' => $row->created_at,
            'updated_at' => $row->updated_at,
        ];
    }

    /** @return array<string, mixed> */
    private function mapGachaCoreVersion(
        object $row,
        ?object $presentation = null
    ): array
    {
        $assetId = $presentation === null
            ? $row->presentation_asset_id
            : $presentation->current_presentation_asset_id;
        $asset = $assetId === null
            ? null
            : DB::table('catalog_presentation_assets')
                ->where('id', $assetId)
                ->first();
        $publishEndAt = $presentation === null
            ? $row->publish_end_at
            : $presentation->current_publish_end_at;

        return [
            'id' => $row->public_id,
            'version_number' => (int) $row->version_number,
            'status' => $row->status,
            'title' => $presentation === null
                ? $row->title
                : $presentation->current_title,
            'description' => $presentation === null
                ? $row->description
                : $presentation->current_description,
            'notices' => $presentation === null
                ? $row->notices
                : $presentation->current_notices,
            'price_points' => (int) $row->price_points,
            'total_count' => $row->total_count === null ? null : (int) $row->total_count,
            'minimum_exchange_points' => $row->minimum_exchange_points === null ? null : (int) $row->minimum_exchange_points,
            'effect_series' => $presentation?->gacha_type === 'standard'
                ? $presentation->current_effect_series
                : $row->effect_series,
            'daily_draw_limit' => (int) ($row->daily_draw_limit ?? 0),
            'audience_code' => $row->audience_code ?? 'all_users',
            'member_rank_mode' => $row->member_rank_mode ?? 'none',
            'member_rank_level' => $row->member_rank_level ?? null,
            ...V2GachaPurchaseCondition::values($row),
            'first_time_eligible_days' => (int) ($row->first_time_eligible_days ?? 7),
            'allowed_draw_counts' => $this->allowedDrawCounts(
                $row->allowed_draw_counts ?? null
            ),
            'presentation_asset' => $asset === null ? null : [
                'id' => $asset->public_id,
                'media_type' => $asset->media_type,
                'mime_type' => $asset->mime_type,
                'alt_text' => $asset->alt_text,
                'public_path' => $asset->is_public ? $asset->public_path : null,
                'is_public' => (bool) $asset->is_public,
            ],
            'publish_start_at' => $this->timestamp($presentation?->current_publish_start_at
                ?? $row->publish_start_at),
            'publish_end_at' => $publishEndAt === null ? null : $this->timestamp($publishEndAt),
            'revision' => (int) $row->revision,
        ];
    }

    /** @return array<string, mixed> */
    private function mapGachaVersion(object $row): array
    {
        $asset = $row->presentation_asset_id === null
            ? null
            : DB::table('catalog_presentation_assets')
                ->where('id', $row->presentation_asset_id)
                ->firstOrFail();
        $probability = $row->published_probability_version_id === null
            ? null
            : DB::table('catalog_probability_versions')
                ->where('id', $row->published_probability_version_id)
                ->firstOrFail();
        $clonedFrom = $row->cloned_from_version_id === null
            ? null
            : DB::table('catalog_gacha_versions')
                ->where('id', $row->cloned_from_version_id)
                ->firstOrFail();
        $prizes = DB::table('catalog_gacha_version_prizes as relation')
            ->join('catalog_prizes as prize', 'prize.id', '=', 'relation.prize_id')
            ->leftJoin('catalog_ranks as rank', 'rank.id', '=', 'relation.rank_id')
            ->leftJoin(
                'catalog_gacha_ranks as gacha_rank',
                'gacha_rank.id',
                '=',
                'relation.gacha_rank_id'
            )
            ->leftJoin(
                'catalog_rank_masters as rank_master',
                'rank_master.id',
                '=',
                'gacha_rank.rank_master_id'
            )
            ->leftJoin(
                'catalog_rank_master_revisions as rank_revision',
                'rank_revision.id',
                '=',
                $this->effectiveRankRevisionReference()
            )
            ->where('relation.gacha_version_id', $row->id)
            ->orderBy('relation.sort_order')
            ->orderBy('relation.id')
            ->get([
                'prize.public_id as prize_id',
                'prize.code as prize_code',
                'relation.display_name as prize_name',
                DB::raw('COALESCE(rank_master.public_id, rank.public_id) as rank_id'),
                'relation.rank_code as rank_code',
                DB::raw(
                    'COALESCE(rank_revision.rank_name, relation.rank_display_name) as rank_name'
                ),
                'relation.initial_inventory',
                'relation.sort_order',
            ])->map(fn (object $relation): array => [
                'prize' => [
                    'id' => $relation->prize_id,
                    'code' => $relation->prize_code,
                    'name' => $relation->prize_name,
                    'rank' => [
                        'id' => $relation->rank_id,
                        ...($relation->rank_code === null
                            ? []
                            : ['code' => $relation->rank_code]),
                        'name' => $relation->rank_name,
                    ],
                ],
                'initial_inventory' => (int) $relation->initial_inventory,
                'sort_order' => (int) $relation->sort_order,
            ])->all();

        return [
            'id' => $row->public_id,
            'version_number' => (int) $row->version_number,
            'status' => $row->status,
            'title' => $row->title,
            'description' => $row->description,
            'notices' => $row->notices,
            'price_points' => (int) $row->price_points,
            'total_count' => $row->total_count === null ? null : (int) $row->total_count,
            'minimum_exchange_points' => $row->minimum_exchange_points === null ? null : (int) $row->minimum_exchange_points,
            'effect_series' => $row->effect_series,
            'daily_draw_limit' => (int) ($row->daily_draw_limit ?? 0),
            'audience_code' => $row->audience_code ?? 'all_users',
            'member_rank_mode' => $row->member_rank_mode ?? 'none',
            'member_rank_level' => $row->member_rank_level ?? null,
            ...V2GachaPurchaseCondition::values($row),
            'first_time_eligible_days' => (int) ($row->first_time_eligible_days ?? 7),
            'allowed_draw_counts' => $this->allowedDrawCounts(
                $row->allowed_draw_counts ?? null
            ),
            'presentation_asset' => $asset === null ? null : [
                'id' => $asset->public_id,
                'media_type' => $asset->media_type,
                'mime_type' => $asset->mime_type,
                'alt_text' => $asset->alt_text,
                'public_path' => $asset->is_public ? $asset->public_path : null,
                'is_public' => (bool) $asset->is_public,
            ],
            'published_probability_version' => $probability === null ? null : [
                'id' => $probability->public_id,
                'version_number' => (int) $probability->version_number,
                'status' => $probability->status,
            ],
            'cloned_from_version' => $clonedFrom === null ? null : [
                'id' => $clonedFrom->public_id,
                'version_number' => (int) $clonedFrom->version_number,
            ],
            'publish_start_at' => $row->publish_start_at,
            'publish_end_at' => $row->publish_end_at,
            'published_at' => $row->published_at,
            'prizes' => $prizes,
            'is_archived' => $row->archived_at !== null,
            'revision' => (int) $row->revision,
            'archived_at' => $row->archived_at,
            'created_at' => $row->created_at,
            'updated_at' => $row->updated_at,
        ];
    }

    /** @return array<string, mixed> */
    private function mapPrize(object $row): array
    {
        return [
            'external_id' => $row->external_id,
            'id' => $row->public_id,
            'code' => $row->code,
            'name' => $row->display_name,
            'description' => $row->description,
            'display_price' => (int) $row->display_price,
            'exchange_points' => (int) $row->exchange_points,
            'shipping_only' => (bool) $row->shipping_only,
            'is_visible' => (bool) $row->is_visible,
            'rank' => [
                'id' => $row->rank_public_id,
                ...($row->rank_code === null ? [] : ['code' => $row->rank_code]),
                'name' => $row->rank_name,
                'sort_order' => (int) $row->rank_sort_order,
            ],
            'presentation_asset' => $row->asset_public_id === null
                ? null
                : [
                    'id' => $row->asset_public_id,
                    'media_type' => $row->asset_media_type,
                    'mime_type' => $row->asset_mime_type,
                    'alt_text' => $row->asset_alt_text,
                    'public_path' => $row->asset_is_public
                        ? $row->asset_public_path
                        : null,
                    'is_public' => (bool) $row->asset_is_public,
                ],
            'is_archived' => $row->archived_at !== null,
            'revision' => (int) $row->revision,
            'archived_at' => $row->archived_at,
            'created_at' => $row->created_at,
            'updated_at' => $row->updated_at,
        ];
    }

    /** @return array<string, mixed>|null */
    private function mapAssetReference(?object $asset): ?array
    {
        if ($asset === null) {
            return null;
        }

        return [
            'id' => $asset->public_id,
            'media_type' => $asset->media_type,
            'mime_type' => $asset->mime_type,
            'alt_text' => $asset->alt_text,
            'public_path' => $asset->is_public ? $asset->public_path : null,
            'is_public' => (bool) $asset->is_public,
        ];
    }

    /** @return array<string, mixed> */
    private function mapAsset(object $row): array
    {
        return [
            'id' => $row->public_id,
            'media_type' => $row->media_type,
            'mime_type' => $row->mime_type,
            'byte_size' => (int) $row->byte_size,
            'alt_text' => $row->alt_text,
            'public_path' => $row->is_public ? $row->public_path : null,
            'checksum_sha256' => $row->checksum_sha256,
            'is_public' => (bool) $row->is_public,
            'is_archived' => $row->archived_at !== null,
            'revision' => (int) $row->revision,
            'archived_at' => $row->archived_at,
            'created_at' => $row->created_at,
            'updated_at' => $row->updated_at,
        ];
    }

    /** @return array<string, mixed> */
    private function mapRankEffect(object $row): array
    {
        return [
            ...$this->mapAsset($row),
            'is_default' => (bool) $row->is_default_rank_video,
            'content_path' => '/admin/api/v2/catalog/presentation-assets/'
                .$row->public_id.'/content',
        ];
    }

    /** @return list<array{status: string, count: int}> */
    private function statusSummary(mixed $value): array
    {
        $counts = is_string($value)
            ? json_decode($value, true, 16, JSON_THROW_ON_ERROR)
            : $value;
        if (! is_array($counts)) {
            return [];
        }
        $grouped = [];
        foreach ($counts as $status => $count) {
            if (! is_string($status) || ! is_numeric($count)) {
                continue;
            }
            $group = self::PRIZE_STATUS_GROUPS[$status] ?? $status;
            $grouped[$group] = ($grouped[$group] ?? 0) + (int) $count;
        }
        $order = ['selection_pending', 'shipping', 'point_exchange', 'expired', 'hold', 'canceled'];
        $positions = array_flip($order);
        uksort($grouped, fn (string $left, string $right): int =>
            ($positions[$left] ?? PHP_INT_MAX)
            <=> ($positions[$right] ?? PHP_INT_MAX));

        return collect($grouped)->map(
            fn (int $count, string $status): array => compact('status', 'count')
        )->values()->all();
    }

    private function effectiveRankRevisionReference(): \Illuminate\Database\Query\Expression
    {
        return DB::raw('COALESCE((SELECT frozen.published_rank_revision_id FROM catalog_gacha_version_prizes frozen '.
            'JOIN catalog_gacha_versions version ON version.id = frozen.gacha_version_id '.
            'WHERE frozen.gacha_rank_id = gacha_rank.id AND version.status = \'published\' '.
            'ORDER BY version.version_number DESC LIMIT 1), gacha_rank.preferred_rank_revision_id, rank_master.current_revision_id)');
    }

    /** @param list<array<string, mixed>> $prizes */
    private function statusSummaryFromPrizes(array $prizes): array
    {
        $counts = [];
        foreach ($prizes as $prize) {
            $status = (string) $prize['status'];
            $counts[$status] = ($counts[$status] ?? 0) + 1;
        }

        return $this->statusSummary($counts);
    }

    /** @return array<string, mixed> */
    private function mapUsageHistoryPrize(object $row): array
    {
        $snapshot = is_string($row->display_snapshot)
            ? json_decode($row->display_snapshot, true, 32, JSON_THROW_ON_ERROR)
            : $row->display_snapshot;
        $snapshot = is_array($snapshot) ? $snapshot : [];
        $prize = is_array($snapshot['prize'] ?? null) ? $snapshot['prize'] : [];
        $rank = is_array($snapshot['rank'] ?? null) ? $snapshot['rank'] : [];
        $asset = is_array($prize['presentation_asset'] ?? null)
            ? $prize['presentation_asset']
            : null;

        return [
            'draw_result_id' => (string) $row->draw_result_public_id,
            'sequence' => (int) $row->request_sequence,
            'prize_id' => (string) ($prize['id'] ?? ''),
            'rank' => [
                'id' => (string) ($rank['id'] ?? ''),
                'name' => (string) ($rank['name'] ?? ''),
            ],
            'prize_name' => (string) ($prize['name'] ?? ''),
            'thumbnail' => $this->snapshotAsset($asset),
            'exchange_points' => (int) $row->exchange_point_snapshot,
            'status' => (string) $row->status,
            'status_updated_at' => $this->timestamp($row->status_updated_at),
        ];
    }

    /** @return array<string, mixed>|null */
    private function snapshotAsset(?array $asset): ?array
    {
        if ($asset === null || ! is_string($asset['id'] ?? null)) {
            return null;
        }

        return [
            'id' => $asset['id'],
            'media_type' => (string) ($asset['media_type'] ?? ''),
            'mime_type' => (string) ($asset['mime_type'] ?? ''),
            'alt_text' => is_string($asset['alt_text'] ?? null) ? $asset['alt_text'] : null,
            'public_path' => ($asset['is_public'] ?? false) === true
                && is_string($asset['public_path'] ?? null)
                    ? $asset['public_path']
                    : null,
            'is_public' => ($asset['is_public'] ?? false) === true,
        ];
    }

    private function timestamp(mixed $value): string
    {
        return CarbonImmutable::parse($value)->utc()->toIso8601String();
    }

    /** @return list<int> */
    private function allowedDrawCounts(mixed $value): array
    {
        if ($value === null) {
            return [1, 5, 10];
        }
        if (is_string($value)) {
            $value = json_decode($value, true);
        }
        if (! is_array($value)) {
            return [];
        }

        return array_values(array_filter(
            [1, 5, 10, 100, 1000],
            static fn (int $count): bool => in_array($count, $value, true)
        ));
    }

    private function invalidQuery(): V2CatalogException
    {
        return new V2CatalogException(
            'INVALID_CATALOG_QUERY',
            422,
            'The catalog query is invalid.'
        );
    }

    private function invalidCursor(): V2CatalogException
    {
        return new V2CatalogException(
            'INVALID_CURSOR',
            422,
            'The catalog cursor is invalid.'
        );
    }

    private function notFound(): V2CatalogException
    {
        return new V2CatalogException(
            'CATALOG_RESOURCE_NOT_FOUND',
            404,
            'The catalog resource was not found.'
        );
    }
}
