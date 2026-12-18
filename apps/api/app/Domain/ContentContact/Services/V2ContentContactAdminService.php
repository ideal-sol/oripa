<?php

namespace App\Domain\ContentContact\Services;

use App\Domain\Audit\V2\Services\V2AuditLogService;
use App\Domain\ContentContact\Contracts\V2BannerImportExecution;
use App\Domain\ContentContact\Exceptions\V2ContentContactException;
use App\Domain\Identity\Contracts\V2AdminAuthorizationContext;
use App\Domain\Identity\Enums\V2Permission;
use App\Domain\Identity\Services\V2AdminFreshMfaAuthorizer;
use App\Domain\Identity\Services\V2EmailNormalizer;
use App\Domain\Outbox\Services\V2OutboxService;
use App\Domain\Point\Exceptions\V2PointException;
use App\Domain\Point\Services\V2PointIdempotencyService;
use App\Domain\Point\ValueObjects\V2IdempotencyClaim;
use App\Models\V2\Admin;
use App\Support\V2DatabaseTimestamp;
use App\Support\V2ExternalId;
use App\Support\V2HmacKeyring;
use Carbon\CarbonImmutable;
use Illuminate\Database\Query\Builder;
use Illuminate\Support\Facades\Crypt;
use Illuminate\Database\QueryException;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Storage;
use Illuminate\Support\Str;
use Normalizer;

final class V2ContentContactAdminService
{
    private const TYPES = [
        'banner' => ['content_banners', 'banner_id', 'code'],
        'notice' => ['content_notices', 'notice_id', 'slug'],
        'static-page' => ['content_static_pages', 'static_page_id', 'slug'],
    ];

    private const CONTACT_TRANSITIONS = [
        'new' => ['replied', 'closed'],
        'in_progress' => ['replied', 'closed'],
        'replied' => ['closed'],
        'closed' => [],
    ];

    public function __construct(
        private readonly V2AdminFreshMfaAuthorizer $authorizer,
        private readonly V2EmailNormalizer $emails,
        private readonly V2ContentCursor $cursor,
        private readonly V2ContentHtmlSanitizer $sanitizer,
        private readonly V2PointIdempotencyService $idempotency,
        private readonly V2AuditLogService $audit,
        private readonly V2OutboxService $outbox,
        private readonly V2HmacKeyring $keyring
    ) {
    }

    /** @return array<string, mixed> */
    public function contentList(
        V2AdminAuthorizationContext $context,
        string $type,
        ?string $cursor,
        int $limit,
        ?string $status = null
    ): array {
        $this->authorizer->authorizePermission($context, V2Permission::ReadContent);
        [$table, $ownerColumn] = $this->type($type);
        $after = $this->cursor->decode($cursor);
        $limit = $this->limit($limit);
        $statuses = $this->statusFilter($status, ['draft', 'published', 'archived']);
        $latestVersions = DB::table('content_versions')
            ->select($ownerColumn)
            ->selectRaw('MAX(version_number) AS latest_version_number')
            ->whereNotNull($ownerColumn)
            ->groupBy($ownerColumn);
        $rows = DB::table($table.' as p')
            ->leftJoin(
                'content_versions as published',
                'published.id',
                '=',
                'p.published_version_id'
            )
            ->leftJoinSub($latestVersions, 'latest_numbers', function ($join) use ($ownerColumn): void {
                $join->on('latest_numbers.'.$ownerColumn, '=', 'p.id');
            })
            ->leftJoin('content_versions as latest', function ($join) use ($ownerColumn): void {
                $join->on('latest.'.$ownerColumn, '=', 'p.id')
                    ->on('latest.version_number', '=', 'latest_numbers.latest_version_number');
            })
            ->select([
                'p.*',
                'published.public_id as published_version_public_id',
                'latest.public_id as latest_version_public_id',
                'latest.version_number as latest_version_number',
                'latest.status as latest_version_status',
                'latest.title as latest_title',
                'latest.summary as latest_summary',
                'latest.body_html as latest_body_html',
                'latest.link_url as latest_link_url',
                'latest.sort_order as latest_sort_order',
                'latest.is_important as latest_is_important',
                'latest.publish_start_at as latest_publish_start_at',
                'latest.publish_end_at as latest_publish_end_at',
                'latest.content_checksum as latest_content_checksum',
                'latest.published_at as latest_published_at',
            ])
            ->selectSub(
                DB::table('content_version_assets as latest_asset_link')
                    ->join(
                        'catalog_presentation_assets as latest_asset',
                        'latest_asset.id',
                        '=',
                        'latest_asset_link.presentation_asset_id'
                    )
                    ->select('latest_asset.public_id')
                    ->whereColumn('latest_asset_link.content_version_id', 'latest.id')
                    ->whereIn('latest_asset_link.usage_type', ['image', 'thumbnail'])
                    ->orderBy('latest_asset_link.sort_order')
                    ->orderBy('latest_asset_link.id')
                    ->limit(1),
                'latest_asset_public_id'
            )
            ->when($statuses !== null, fn (Builder $query) => $query->whereIn('p.status', $statuses))
            ->when(
                $after !== null,
                fn (Builder $query) => $query->where('p.id', '<', $after)
            )
            ->orderByDesc('p.id')
            ->limit($limit + 1)
            ->get();
        $hasMore = $rows->count() > $limit;
        $items = $rows->take($limit)->map(fn (object $row): array => [
            'id' => $row->public_id,
            'identifier' => $row->code ?? $row->slug,
            'status' => $row->status,
            'is_legal' => property_exists($row, 'is_legal') ? (bool) $row->is_legal : false,
            'published_version_id' => $row->published_version_public_id,
            'latest_version' => $this->latestVersion($row),
            'created_at' => CarbonImmutable::parse($row->created_at)->toIso8601String(),
            'updated_at' => CarbonImmutable::parse($row->updated_at)->toIso8601String(),
        ])->all();

        return [
            'items' => $items,
            'next_cursor' => $hasMore
                ? $this->cursor->encode((int) $rows->get($limit - 1)->id)
                : null,
        ];
    }

    /** @return array<string, mixed> */
    public function bannerCategories(V2AdminAuthorizationContext $context): array
    {
        $this->authorizer->authorizePermission($context, V2Permission::ReadContent);

        return [
            'items' => DB::table('content_banner_categories')
                ->orderBy('name')->orderBy('id')
                ->get(['public_id', 'name', 'created_at'])
                ->map(static fn (object $row): array => [
                    'id' => $row->public_id,
                    'name' => $row->name,
                    'created_at' => CarbonImmutable::parse($row->created_at)->toIso8601String(),
                ])->all(),
        ];
    }

    /** @param array<string, mixed> $input @return array<string, mixed> */
    public function createBannerCategory(
        V2AdminAuthorizationContext $context,
        array $input,
        string $idempotencyKey
    ): array {
        $admin = $this->authorizer->authorizePermission($context, V2Permission::ManageContent);
        $this->assertFields($input, ['name'], ['name']);
        $name = $this->plainText($input['name'], 1, 100);
        $normalized = mb_strtolower($name, 'UTF-8');

        return DB::transaction(function () use (
            $context,
            $admin,
            $idempotencyKey,
            $name,
            $normalized
        ): array {
            $claim = $this->claimBannerMutation($admin, $idempotencyKey, [
                'action' => 'category.create',
                'name' => $name,
            ]);
            if ($claim->replay) {
                return $this->bannerReplay($claim);
            }
            $publicId = (string) Str::uuid7();
            $now = now()->startOfSecond();
            try {
                DB::table('content_banner_categories')->insert([
                    'public_id' => $publicId,
                    'name' => $name,
                    'normalized_name' => $normalized,
                    'created_at' => V2DatabaseTimestamp::format($now),
                    'updated_at' => V2DatabaseTimestamp::format($now),
                ]);
            } catch (\Throwable) {
                throw $this->conflict('BANNER_CATEGORY_NAME_CONFLICT');
            }
            $result = [
                'id' => $publicId,
                'name' => $name,
                'created_at' => CarbonImmutable::parse($now)->toIso8601String(),
            ];
            $this->auditContent('content.banner_category_created', $context, 'banner_category', $publicId);
            $this->completeBannerMutation($claim, 'banner_category', $publicId, $result, 201);

            return [...$result, 'idempotent_replay' => false];
        }, 3);
    }

    /** @return array<string, mixed> */
    public function pageCategories(V2AdminAuthorizationContext $context): array
    {
        $this->authorizer->authorizePermission($context, V2Permission::ReadContent);

        return ['items' => DB::table('content_page_categories')
            ->orderBy('name')->orderBy('id')->get()
            ->map(static fn (object $row): array => [
                'id' => $row->public_id,
                'name' => $row->name,
                'visibility' => $row->is_visible ? 'visible' : 'hidden',
                'created_at' => CarbonImmutable::parse($row->created_at)->toIso8601String(),
            ])->all()];
    }

    /** @param array<string, mixed> $input @return array<string, mixed> */
    public function createPageCategory(
        V2AdminAuthorizationContext $context,
        array $input,
        string $idempotencyKey
    ): array {
        $admin = $this->authorizer->authorizePermission($context, V2Permission::ManageContent);
        $this->assertFields($input, ['name', 'visibility'], ['name', 'visibility']);
        $name = $this->plainText($input['name'], 1, 100);
        $visibility = $this->pageVisibility($input['visibility']);
        $normalized = mb_strtolower($name, 'UTF-8');

        return DB::transaction(function () use ($context, $admin, $idempotencyKey, $name, $visibility, $normalized): array {
            $claim = $this->claimPageMutation($admin, $idempotencyKey, [
                'action' => 'category.create', 'name' => $name, 'visibility' => $visibility,
            ]);
            if ($claim->replay) {
                return $this->pageReplay($claim);
            }
            $publicId = (string) Str::uuid7();
            $now = now()->startOfSecond();
            try {
                DB::table('content_page_categories')->insert([
                    'public_id' => $publicId, 'name' => $name,
                    'normalized_name' => $normalized, 'is_visible' => $visibility === 'visible',
                    'created_at' => V2DatabaseTimestamp::format($now), 'updated_at' => V2DatabaseTimestamp::format($now),
                ]);
            } catch (\Throwable) {
                throw $this->conflict('PAGE_CATEGORY_NAME_CONFLICT');
            }
            $result = [
                'id' => $publicId, 'name' => $name, 'visibility' => $visibility,
                'created_at' => CarbonImmutable::parse($now)->toIso8601String(),
            ];
            $this->auditContent('content.page_category_created', $context, 'page_category', $publicId);
            $this->completePageMutation($claim, 'page_category', $publicId, $result, 201);

            return [...$result, 'idempotent_replay' => false];
        }, 3);
    }

    /** @return array<string, mixed> */
    public function managedPages(
        V2AdminAuthorizationContext $context,
        ?string $cursor,
        int $limit,
        ?string $status = null
    ): array {
        $this->authorizer->authorizePermission($context, V2Permission::ReadContent);
        $after = $this->cursor->decode($cursor);
        $limit = $this->limit($limit);
        $statuses = $this->statusFilter($status, ['draft', 'published']);
        $latest = DB::table('content_versions')->select('static_page_id')
            ->selectRaw('MAX(version_number) AS version_number')
            ->whereNotNull('static_page_id')->groupBy('static_page_id');
        $rows = DB::table('content_static_pages as page')
            ->joinSub($latest, 'latest_number', fn ($join) => $join->on('latest_number.static_page_id', '=', 'page.id'))
            ->join('content_versions as version', function ($join): void {
                $join->on('version.static_page_id', '=', 'page.id')
                    ->on('version.version_number', '=', 'latest_number.version_number');
            })
            ->leftJoin('content_page_categories as category', 'category.id', '=', 'version.page_category_id')
            ->where('page.status', '<>', 'archived')
            ->when($statuses !== null, fn (Builder $query) => $query->whereIn('page.status', $statuses))
            ->when($after !== null, fn (Builder $query) => $query->where('page.id', '<', $after))
            ->orderByDesc('page.id')->limit($limit + 1)
            ->get($this->managedPageColumns());
        $hasMore = $rows->count() > $limit;

        return [
            'items' => $rows->take($limit)->map(fn (object $row): array => $this->managedPageResult($row))->all(),
            'next_cursor' => $hasMore ? $this->cursor->encode((int) $rows->get($limit - 1)->internal_cursor) : null,
        ];
    }

    /** @return array<string, mixed> */
    public function managedPage(V2AdminAuthorizationContext $context, string $publicId): array
    {
        $this->authorizer->authorizePermission($context, V2Permission::ReadContent);
        $this->uuid($publicId, 'PAGE_REQUEST_INVALID');

        return $this->managedPageByPublicId($publicId);
    }

    /** @param array<string, mixed> $input @return array<string, mixed> */
    public function createManagedPage(
        V2AdminAuthorizationContext $context,
        array $input,
        string $idempotencyKey
    ): array {
        $admin = $this->authorizer->authorizePermission($context, V2Permission::ManageContent);
        $payload = $this->pageInput($input);

        return DB::transaction(function () use ($context, $admin, $idempotencyKey, $payload): array {
            $claim = $this->claimPageMutation($admin, $idempotencyKey, ['action' => 'page.create', 'input' => $payload]);
            if ($claim->replay) {
                return $this->pageReplay($claim);
            }
            $publicId = (string) Str::uuid7();
            $now = now()->startOfSecond();
            try {
                $parentId = DB::table('content_static_pages')->insertGetId([
                    'public_id' => $publicId, 'slug' => $payload['slug'],
                    'is_legal' => in_array($payload['slug'], (array) config('v2_content_contact.legal_slugs', []), true),
                    'show_in_footer' => $payload['show_in_footer'] ?? false,
                    'status' => 'draft', 'created_at' => V2DatabaseTimestamp::format($now), 'updated_at' => V2DatabaseTimestamp::format($now),
                ]);
            } catch (\Throwable) {
                throw $this->conflict('PAGE_SLUG_CONFLICT');
            }
            $version = $this->createVersionRow('static-page', 'static_page_id', (int) $parentId, 1, $this->pageVersionInput($payload), $admin);
            $versionId = (int) DB::table('content_versions')->where('public_id', $version['id'])->value('id');
            $this->applyPageVisibility((int) $parentId, $versionId, $payload['visibility'], $admin);
            $this->auditContent('content.page_created', $context, 'static-page', $publicId, [
                'version_public_id' => $version['id'], 'category_public_id' => $payload['category_id'],
                'visibility' => $payload['visibility'],
                'show_in_footer' => $payload['show_in_footer'] ?? false,
                'footer_sort_order' => $payload['footer_sort_order'] ?? 0,
            ]);
            $result = $this->managedPageByPublicId($publicId);
            $this->completePageMutation($claim, 'content_static_page', $publicId, $result, 201);

            return [...$result, 'idempotent_replay' => false];
        }, 3);
    }

    /** @param array<string, mixed> $input @return array<string, mixed> */
    public function updateManagedPage(
        V2AdminAuthorizationContext $context,
        string $publicId,
        array $input,
        string $idempotencyKey
    ): array {
        $admin = $this->authorizer->authorizePermission($context, V2Permission::ManageContent);
        $this->uuid($publicId, 'PAGE_REQUEST_INVALID');
        $payload = $this->pageInput($input);

        return DB::transaction(function () use ($context, $admin, $idempotencyKey, $publicId, $payload): array {
            $claim = $this->claimPageMutation($admin, $idempotencyKey, [
                'action' => 'page.update', 'page_id' => $publicId, 'input' => $payload,
            ]);
            if ($claim->replay) {
                return $this->pageReplay($claim);
            }
            $parent = DB::table('content_static_pages')->where('public_id', $publicId)->lockForUpdate()->first();
            if ($parent === null) {
                throw $this->notFound('PAGE_NOT_FOUND');
            }
            if ($parent->status === 'archived') {
                throw $this->conflict('PAGE_ARCHIVED');
            }
            $latest = DB::table('content_versions')->where('static_page_id', $parent->id)
                ->orderByDesc('version_number')->first(['version_number', 'sort_order']);
            if ($latest === null) {
                throw $this->notFound('PAGE_VERSION_NOT_FOUND');
            }
            $number = (int) $latest->version_number + 1;
            $version = $this->createVersionRow(
                'static-page',
                'static_page_id',
                (int) $parent->id,
                $number,
                $this->pageVersionInput($payload, (int) $latest->sort_order),
                $admin
            );
            try {
                DB::table('content_static_pages')->where('id', $parent->id)->update([
                    'slug' => $payload['slug'],
                    'is_legal' => in_array($payload['slug'], (array) config('v2_content_contact.legal_slugs', []), true),
                    'show_in_footer' => $payload['show_in_footer'] ?? (bool) $parent->show_in_footer,
                    'updated_at' => V2DatabaseTimestamp::format(now()->startOfSecond()),
                ]);
            } catch (\Throwable) {
                throw $this->conflict('PAGE_SLUG_CONFLICT');
            }
            $versionId = (int) DB::table('content_versions')->where('public_id', $version['id'])->value('id');
            $this->applyPageVisibility((int) $parent->id, $versionId, $payload['visibility'], $admin);
            $this->auditContent('content.page_updated', $context, 'static-page', $publicId, [
                'version_public_id' => $version['id'], 'category_public_id' => $payload['category_id'],
                'visibility' => $payload['visibility'],
                'show_in_footer' => $payload['show_in_footer'] ?? (bool) $parent->show_in_footer,
                'footer_sort_order' => $payload['footer_sort_order'] ?? (int) $latest->sort_order,
            ]);
            $result = $this->managedPageByPublicId($publicId);
            $this->completePageMutation($claim, 'content_static_page', $publicId, $result);

            return [...$result, 'idempotent_replay' => false];
        }, 3);
    }

    /** @return array<string, mixed> */
    public function managedBanners(
        V2AdminAuthorizationContext $context,
        ?string $cursor,
        int $limit,
        ?string $categoryPublicId,
        ?string $status = null,
        mixed $externalId = null
    ): array {
        $this->authorizer->authorizePermission($context, V2Permission::ReadContent);
        $externalId = V2ExternalId::normalize($externalId, $this->invalid('BANNER_EXTERNAL_ID_INVALID'));
        $after = $this->cursor->decode($cursor);
        $limit = $this->limit($limit);
        $statuses = $this->statusFilter($status, ['draft', 'published']);
        $categoryId = null;
        if ($categoryPublicId !== null) {
            $this->uuid($categoryPublicId, 'BANNER_CATEGORY_INVALID');
            $categoryId = DB::table('content_banner_categories')
                ->where('public_id', $categoryPublicId)->value('id');
            if ($categoryId === null) {
                throw $this->notFound('BANNER_CATEGORY_NOT_FOUND');
            }
        }
        $latestVersions = DB::table('content_versions')
            ->select('banner_id')->selectRaw('MAX(version_number) AS version_number')
            ->whereNotNull('banner_id')->groupBy('banner_id');
        $rows = DB::table('content_banners as banner')
            ->joinSub($latestVersions, 'latest_number', function ($join): void {
                $join->on('latest_number.banner_id', '=', 'banner.id');
            })
            ->join('content_versions as version', function ($join): void {
                $join->on('version.banner_id', '=', 'banner.id')
                    ->on('version.version_number', '=', 'latest_number.version_number');
            })
            ->join('content_banner_categories as category', 'category.id', '=', 'version.banner_category_id')
            ->join('content_version_assets as link', function ($join): void {
                $join->on('link.content_version_id', '=', 'version.id')
                    ->where('link.usage_type', '=', 'image');
            })
            ->join('catalog_presentation_assets as asset', 'asset.id', '=', 'link.presentation_asset_id')
            ->where('banner.status', '<>', 'archived')
            ->when($externalId !== null, fn (Builder $query) => $query->where('banner.external_id', $externalId))
            ->when($statuses !== null, fn (Builder $query) => $query->whereIn('banner.status', $statuses))
            ->when($categoryId !== null, fn (Builder $query) =>
                $query->where('version.banner_category_id', $categoryId))
            ->when($after !== null, fn (Builder $query) => $query->where('banner.id', '<', $after))
            ->orderByDesc('banner.id')->limit($limit + 1)
            ->get([
                'banner.id as internal_cursor',
                'banner.public_id',
                'banner.external_id', 'banner.exchange_only',
                'banner.status',
                'banner.created_at',
                'banner.updated_at',
                'version.public_id as version_public_id',
                'version.version_number',
                'version.title',
                'version.show_on_top',
                'version.link_url',
                'category.public_id as category_public_id',
                'category.name as category_name',
                'asset.public_id as asset_public_id',
            ]);
        $hasMore = $rows->count() > $limit;
        $items = $rows->take($limit)->map(fn (object $row): array => $this->managedBanner($row))->all();

        return [
            'items' => $items,
            'next_cursor' => $hasMore
                ? $this->cursor->encode((int) $rows->get($limit - 1)->internal_cursor)
                : null,
        ];
    }

    /** @return array{content: string, mime_type: string} */
    public function bannerAssetContent(
        V2AdminAuthorizationContext $context,
        string $publicId
    ): array {
        $this->authorizer->authorizePermission($context, V2Permission::ReadContent);
        $this->uuid($publicId, 'BANNER_ASSET_INVALID');
        $asset = DB::table('catalog_presentation_assets')
            ->where('public_id', $publicId)
            ->where('media_type', 'image')
            ->where('is_public', true)
            ->whereNull('archived_at')
            ->first(['storage_identifier', 'mime_type']);
        if ($asset === null) {
            throw $this->notFound('BANNER_ASSET_NOT_FOUND');
        }
        $disk = Storage::disk(config('filesystems.default'));
        if (! $disk->exists($asset->storage_identifier)) {
            throw $this->notFound('BANNER_ASSET_NOT_FOUND');
        }

        return [
            'content' => $disk->get($asset->storage_identifier),
            'mime_type' => $asset->mime_type,
        ];
    }

    /** @param array<string, mixed> $input @return array<string, mixed> */
    public function createManagedBanner(
        V2AdminAuthorizationContext $context,
        array $input,
        string $idempotencyKey
    ): array {
        $admin = $this->authorizer->authorizePermission($context, V2Permission::ManageContent);
        return $this->createAuthorizedBanner($context, $admin, $input, $idempotencyKey);
    }

    private function createAuthorizedBanner(
        V2AdminAuthorizationContext|V2BannerImportExecution $context,
        Admin $admin,
        array $input,
        string $idempotencyKey
    ): array {
        $payload = $this->bannerInput($input, true);

        return $this->bannerExternalIdMutation(fn (): array => DB::transaction(function () use (
            $context,
            $admin,
            $idempotencyKey,
            $payload
        ): array {
            $claim = $this->claimBannerMutation($admin, $idempotencyKey, [
                'action' => 'banner.create',
                'input' => $payload,
            ]);
            if ($claim->replay) {
                return $this->bannerReplay($claim);
            }
            $publicId = (string) Str::uuid7();
            $now = now()->startOfSecond();
            if (($payload['exchange_only'] ?? false) && DB::scalar('SELECT game_banner_used(NULL,?)', [$payload['external_id'] ?? null])) {
                throw $this->conflict('BANNER_CLASSIFICATION_IMMUTABLE');
            }
            $parentId = DB::table('content_banners')->insertGetId([
                'public_id' => $publicId,
                'code' => 'banner-'.str_replace('-', '', $publicId),
                'external_id' => $payload['external_id'] ?? null,
                'exchange_only' => $payload['exchange_only'] ?? false,
                'model_number' => $context instanceof V2BannerImportExecution ? $context->row->model_number : null,
                'status' => 'draft',
                'created_at' => V2DatabaseTimestamp::format($now),
                'updated_at' => V2DatabaseTimestamp::format($now),
            ]);
            $version = $this->createVersionRow(
                'banner',
                'banner_id',
                (int) $parentId,
                1,
                $this->bannerVersionInput($payload),
                $admin
            );
            $this->auditContent('content.banner_created', $context, 'banner', $publicId, [
                'version_public_id' => $version['id'],
                'category_public_id' => $payload['category_id'],
                'show_on_top' => $payload['show_on_top'],
                'external_id_before' => null,
                'external_id_after' => $payload['external_id'] ?? null,
                'exchange_only_before' => null,
                'exchange_only_after' => $payload['exchange_only'] ?? false,
                ...($context instanceof V2BannerImportExecution ? [
                    'model_number_before' => null,
                    'model_number_after' => $context->row->model_number,
                ] : []),
            ]);
            $result = $this->managedBannerByPublicId($publicId);
            $this->completeBannerMutation($claim, 'content_banner', $publicId, $result, 201);

            return [...$result, 'idempotent_replay' => false];
        }, 3));
    }

    /** @param array<string, mixed> $input @return array<string, mixed> */
    public function updateManagedBanner(
        V2AdminAuthorizationContext $context,
        string $publicId,
        array $input,
        string $idempotencyKey
    ): array {
        $admin = $this->authorizer->authorizePermission($context, V2Permission::ManageContent);
        $this->uuid($publicId);
        $payload = $this->bannerInput($input, false);

        return $this->bannerExternalIdMutation(fn (): array => DB::transaction(function () use (
            $context,
            $admin,
            $idempotencyKey,
            $publicId,
            $payload
        ): array {
            $claim = $this->claimBannerMutation($admin, $idempotencyKey, [
                'action' => 'banner.update',
                'banner_id' => $publicId,
                'input' => $payload,
            ]);
            if ($claim->replay) {
                return $this->bannerReplay($claim);
            }
            $parent = DB::table('content_banners')->where('public_id', $publicId)
                ->lockForUpdate()->first();
            if ($parent === null) {
                throw $this->notFound('BANNER_NOT_FOUND');
            }
            if ($parent->status === 'archived') {
                throw $this->conflict('BANNER_ARCHIVED');
            }
            $external = array_key_exists('external_id', $payload) ? $payload['external_id'] : $parent->external_id;
            if ($external !== $parent->external_id) {
                $this->assertRemovableBanner($parent);
            }
            if (($payload['exchange_only'] ?? $parent->exchange_only) && DB::scalar('SELECT game_banner_used(NULL,?)', [$external])) {
                throw $this->conflict('BANNER_CLASSIFICATION_IMMUTABLE');
            }
            if (array_key_exists('exchange_only', $payload) && $payload['exchange_only'] !== (bool) $parent->exchange_only) {
                $used = DB::table('catalog_prizes as prize')->join('catalog_gachas as gacha', 'gacha.id', '=', 'prize.gacha_id')
                    ->whereNotNull('gacha.first_published_at')->where(function ($query) use ($parent): void {
                        if ($parent->external_id !== null) {
                            $query->where('prize.external_id', $parent->external_id);
                        }
                        $query->orWhereExists(fn ($assets) => $assets->selectRaw('1')->from('content_versions as version')
                            ->join('content_version_assets as asset', 'asset.content_version_id', '=', 'version.id')
                            ->where('version.banner_id', $parent->id)->where('asset.usage_type', 'image')
                            ->where(function ($images): void {
                                $images->whereColumn('asset.presentation_asset_id', 'prize.presentation_asset_id')
                                    ->orWhereExists(fn ($snapshot) => $snapshot->selectRaw('1')->from('catalog_gacha_version_prizes as snapshot')
                                        ->whereColumn('snapshot.prize_id', 'prize.id')
                                        ->whereColumn('snapshot.presentation_asset_id', 'asset.presentation_asset_id'));
                            }));
                    })->exists();
                if ($used || DB::scalar('SELECT game_banner_used(?,?)', [$parent->id, $parent->external_id])) {
                    throw $this->conflict('BANNER_CLASSIFICATION_IMMUTABLE');
                }
            }
            $latest = DB::table('content_versions')->where('banner_id', $parent->id)
                ->orderByDesc('version_number')->lockForUpdate()->first();
            if ($latest === null) {
                throw $this->notFound('BANNER_VERSION_NOT_FOUND');
            }
            if ($payload['asset_id'] === null) {
                $payload['asset_id'] = DB::table('content_version_assets as link')
                    ->join('catalog_presentation_assets as asset', 'asset.id', '=', 'link.presentation_asset_id')
                    ->where('link.content_version_id', $latest->id)
                    ->where('link.usage_type', 'image')
                    ->value('asset.public_id');
            }
            if ($payload['asset_id'] === null) {
                throw $this->invalid('BANNER_ASSET_REQUIRED');
            }
            // Store the effective classification before attaching the new version's image.
            DB::table('content_banners')->where('id', $parent->id)->update([
                'external_id' => $external,
                'exchange_only' => $payload['exchange_only'] ?? (bool) $parent->exchange_only,
                'updated_at' => V2DatabaseTimestamp::format(now()->startOfSecond()),
            ]);
            $version = $this->createVersionRow(
                'banner',
                'banner_id',
                (int) $parent->id,
                (int) $latest->version_number + 1,
                $this->bannerVersionInput($payload),
                $admin
            );
            $this->auditContent('content.banner_updated', $context, 'banner', $publicId, [
                'version_public_id' => $version['id'],
                'category_public_id' => $payload['category_id'],
                'show_on_top' => $payload['show_on_top'],
                'external_id_before' => $parent->external_id,
                'external_id_after' => array_key_exists('external_id', $payload) ? $payload['external_id'] : $parent->external_id,
                'exchange_only_before' => (bool) $parent->exchange_only,
                'exchange_only_after' => $payload['exchange_only'] ?? (bool) $parent->exchange_only,
            ]);
            $result = $this->managedBannerByPublicId($publicId);
            $this->completeBannerMutation($claim, 'content_banner', $publicId, $result);

            return [...$result, 'idempotent_replay' => false];
        }, 3));
    }

    /** @return array<string, mixed> */
    public function deleteManagedBanner(
        V2AdminAuthorizationContext $context,
        string $publicId,
        string $idempotencyKey
    ): array {
        $admin = $this->authorizer->authorizePermission($context, V2Permission::ManageContent);
        $this->uuid($publicId);

        return DB::transaction(function () use (
            $context,
            $admin,
            $idempotencyKey,
            $publicId
        ): array {
            $claim = $this->claimBannerMutation($admin, $idempotencyKey, [
                'action' => 'banner.delete',
                'banner_id' => $publicId,
            ]);
            if ($claim->replay) {
                return $this->bannerReplay($claim);
            }
            $parent = DB::table('content_banners')->where('public_id', $publicId)
                ->lockForUpdate()->first();
            if ($parent === null) {
                throw $this->notFound('BANNER_NOT_FOUND');
            }
            $this->assertRemovableBanner($parent);
            DB::table('content_banners')->where('id', $parent->id)->update([
                'status' => 'archived',
                'published_version_id' => null,
                'updated_at' => V2DatabaseTimestamp::format(now()->startOfSecond()),
            ]);
            $result = ['id' => $publicId, 'deleted' => true, 'asset_retained' => true];
            $this->auditContent('content.banner_archived', $context, 'banner', $publicId, [
                'asset_retained' => true,
            ]);
            $this->completeBannerMutation($claim, 'content_banner', $publicId, $result);

            return [...$result, 'idempotent_replay' => false];
        }, 3);
    }

    /** @param array<string, mixed> $input @return array<string, mixed> */
    public function uploadBannerAsset(
        V2AdminAuthorizationContext $context,
        array $input,
        string $idempotencyKey
    ): array {
        $admin = $this->authorizer->authorizePermission($context, V2Permission::ManageContent);
        return $this->storeAuthorizedBannerAsset($context, $admin, $input, $idempotencyKey);
    }

    public function uploadBannerImportAsset(string $rowId, #[\SensitiveParameter] string $token, #[\SensitiveParameter] array $input): void
    {
        app(V2BannerImportAssetOperationService::class)->register($rowId, $token, $input);
    }

    public function prepareBannerImportAsset(V2BannerImportExecution $execution, #[\SensitiveParameter] array $input): array
    {
        $execution = $execution->revalidate();
        if (! $execution->row->fetch_image || $execution->row->asset_public_id !== null) {
            throw $this->conflict('BANNER_IMPORT_ASSET_STATE_INVALID');
        }
        [$fileName, $mime, $bytes, $checksum, $extensions] = $this->validatedBannerAsset([
            'file_name' => 'banner-import-'.$execution->row->public_id,
            'mime_type' => $input['mime_type'], 'content_base64' => base64_encode($input['bytes']),
        ]);
        $publicId = (string) Str::uuid7();
        return ['asset_public_id' => $publicId, 'object_key' => $this->bannerAssetObjectKey($publicId, $extensions[$mime]),
            'checksum_sha256' => $checksum, 'mime_type' => $mime, 'byte_size' => strlen($bytes)];
    }

    private function validatedBannerAsset(#[\SensitiveParameter] array $input): array
    {
        $this->assertFields($input, ['file_name', 'mime_type', 'content_base64'], [
            'file_name', 'mime_type', 'content_base64',
        ]);
        $fileName = $this->plainText($input['file_name'], 1, 191);
        $declaredMime = $this->plainText($input['mime_type'], 1, 128);
        if (! is_string($input['content_base64'])) {
            throw $this->invalid('BANNER_ASSET_INVALID');
        }
        $bytes = base64_decode($input['content_base64'], true);
        if (! is_string($bytes) || $bytes === '' || strlen($bytes) > 5 * 1024 * 1024) {
            throw $this->invalid('BANNER_ASSET_INVALID');
        }
        $mime = (new \finfo(FILEINFO_MIME_TYPE))->buffer($bytes);
        $extensions = [
            'image/gif' => 'gif',
            'image/jpeg' => 'jpg',
            'image/png' => 'png',
            'image/webp' => 'webp',
        ];
        if (! is_string($mime) || ! isset($extensions[$mime]) || $mime !== $declaredMime) {
            throw $this->invalid('BANNER_ASSET_INVALID');
        }
        $checksum = hash('sha256', $bytes);
        return [$fileName, $mime, $bytes, $checksum, $extensions];
    }

    private function bannerAssetObjectKey(string $publicId, string $extension): string
    {
        return sprintf('admin-assets/top-banner/%s/%s.%s', now()->format('Y/m'), $publicId, $extension);
    }

    private function storeAuthorizedBannerAsset(
        V2AdminAuthorizationContext $context,
        Admin $admin,
        array $input,
        string $idempotencyKey
    ): array {
        [$fileName, $mime, $bytes, $checksum, $extensions] = $this->validatedBannerAsset($input);
        $storedPath = null;

        try {
            return DB::transaction(function () use (
                $context,
                $admin,
                $idempotencyKey,
                $fileName,
                $mime,
                $bytes,
                $checksum,
                $extensions,
                &$storedPath
            ): array {
                $claim = $this->claimBannerMutation($admin, $idempotencyKey, [
                    'action' => 'asset.upload',
                    'file_name' => $fileName,
                    'mime_type' => $mime,
                    'checksum_sha256' => $checksum,
                ]);
                if ($claim->replay) {
                    return $this->bannerReplay($claim);
                }
                $publicId = (string) Str::uuid7();
                $storedPath = $this->bannerAssetObjectKey($publicId, $extensions[$mime]);
                if (! Storage::disk(config('filesystems.default'))->put($storedPath, $bytes, [
                    'ContentType' => $mime,
                ])) {
                    throw new \RuntimeException('Banner asset storage failed.');
                }
                $this->insertBannerAsset($publicId, $storedPath, $checksum, $mime, strlen($bytes), $fileName);
                $result = [
                    'id' => $publicId,
                    'public_url' => $this->bannerAssetPublicUrl($publicId),
                    'mime_type' => $mime,
                    'byte_size' => strlen($bytes),
                ];
                $this->auditContent('content.banner_asset_uploaded', $context, 'banner_asset', $publicId, [
                    'checksum_sha256' => $checksum,
                    'mime_type' => $mime,
                    'byte_size' => strlen($bytes),
                ]);
                $this->completeBannerMutation($claim, 'catalog_presentation_asset', $publicId, $result, 201);

                return [...$result, 'idempotent_replay' => false];
            }, 3);
        } catch (\Throwable $exception) {
            if ($storedPath !== null) {
                Storage::disk(config('filesystems.default'))->delete($storedPath);
            }
            throw $exception;
        }
    }

    public function finalizeBannerImportAsset(V2BannerImportExecution $execution, string $operationId): array
    {
        $execution = $execution->revalidate();
        $operation = DB::table('content_banner_asset_operations')->where('public_id', $operationId)
            ->where('row_public_id', $execution->row->public_id)->lockForUpdate()->first();
        if ($operation === null || (int) $operation->lease_generation !== (int) $execution->job->lease_generation
            || $operation->last_result !== 'matched' || $operation->status !== 'writing') {
            throw $this->conflict('BANNER_IMPORT_ASSET_STATE_INVALID');
        }
        $fileName = 'banner-import-'.$execution->row->public_id;
        $claim = $this->claimBannerMutation($execution->admin, 'banner-import-asset:'.$execution->row->public_id, [
            'action' => 'asset.upload', 'file_name' => $fileName, 'mime_type' => $operation->mime_type,
            'checksum_sha256' => $operation->checksum_sha256,
        ]);
        if ($claim->replay) {
            return $this->bannerReplay($claim);
        }
        $this->insertBannerAsset($operation->asset_public_id, $operation->object_key, $operation->checksum_sha256,
            $operation->mime_type, $operation->byte_size, $fileName);
        $result = ['id' => $operation->asset_public_id, 'public_url' => $this->bannerAssetPublicUrl($operation->asset_public_id),
            'mime_type' => $operation->mime_type, 'byte_size' => $operation->byte_size];
        $this->auditContent('content.banner_asset_uploaded', $execution, 'banner_asset', $operation->asset_public_id, [
            'checksum_sha256' => $operation->checksum_sha256, 'mime_type' => $operation->mime_type,
            'byte_size' => $operation->byte_size, 'operation_id' => $operation->public_id,
        ]);
        $this->completeBannerMutation($claim, 'catalog_presentation_asset', $operation->asset_public_id, $result, 201);
        return [...$result, 'idempotent_replay' => false];
    }

    private function insertBannerAsset(string $publicId, string $key, string $checksum, string $mime, int $size, string $fileName): void
    {
        $now = V2DatabaseTimestamp::format(now()->startOfSecond());
        DB::table('catalog_presentation_assets')->insert([
            'public_id' => $publicId, 'storage_identifier' => $key, 'public_path' => $this->bannerAssetPublicPath($publicId),
            'checksum_sha256' => $checksum, 'media_type' => 'image', 'mime_type' => $mime,
            'byte_size' => $size, 'alt_text' => $fileName, 'is_public' => true, 'revision' => 1,
            'archived_at' => null, 'created_at' => $now, 'updated_at' => $now,
        ]);
    }

    /** @param array<string, mixed> $input @return array<string, mixed> */
    public function createContent(
        V2AdminAuthorizationContext $context,
        string $type,
        array $input,
        string $idempotencyKey = ''
    ): array {
        $admin = $this->authorizer->authorizePermission(
            $context,
            V2Permission::ManageContent
        );
        [$table, $ownerColumn, $identifierColumn] = $this->type($type);
        $identifier = $this->identifier($input[$identifierColumn] ?? null);
        $isLegal = $type === 'static-page' && in_array(
            $identifier,
            (array) config('v2_content_contact.legal_slugs', []),
            true
        );

        return DB::transaction(function () use (
            $context,
            $type,
            $table,
            $ownerColumn,
            $identifierColumn,
            $identifier,
            $isLegal,
            $input,
            $admin,
            $idempotencyKey
        ): array {
            $claim = null;
            if ($type === 'notice' && $idempotencyKey !== '') {
                $claim = $this->claimNoticeMutation(
                    $admin,
                    $idempotencyKey,
                    ['action' => 'create', 'input' => $input]
                );
                if ($claim->replay) {
                    $data = $claim->record->response_data['data'] ?? null;
                    if (! is_array($data)) {
                        throw new \RuntimeException('Notice replay response is unavailable.');
                    }

                    return [...$data, 'idempotent_replay' => true];
                }
            }
            $publicId = (string) Str::uuid7();
            $now = now()->startOfSecond();
            $parent = [
                'public_id' => $publicId,
                $identifierColumn => $identifier,
                'status' => 'draft',
                'created_at' => V2DatabaseTimestamp::format($now),
                'updated_at' => V2DatabaseTimestamp::format($now),
            ];
            if ($type === 'static-page') {
                $parent['is_legal'] = $isLegal;
            }
            try {
                $parentId = DB::table($table)->insertGetId($parent);
            } catch (\Throwable) {
                throw $this->conflict('CONTENT_IDENTIFIER_CONFLICT');
            }
            $version = $this->createVersionRow(
                $type,
                $ownerColumn,
                $parentId,
                1,
                $input,
                $admin
            );
            $this->auditContent(
                'content.created',
                $context,
                $type,
                $publicId,
                ['version_public_id' => $version['id']]
            );

            $result = [
                'id' => $publicId,
                'identifier' => $identifier,
                'status' => 'draft',
                'is_legal' => $isLegal,
                'versions' => [$version],
            ];
            if ($claim !== null) {
                $this->idempotency->complete(
                    $claim->record,
                    'content_notice',
                    $publicId,
                    ['data' => $result]
                );
                DB::table('idempotency_records')->where('id', $claim->record->id)
                    ->update(['response_status' => 201]);
                $result['idempotent_replay'] = false;
            }

            return $result;
        }, 3);
    }

    /** @return array<string, mixed> */
    public function contentDetail(
        V2AdminAuthorizationContext $context,
        string $type,
        string $publicId
    ): array {
        $this->authorizer->authorizePermission($context, V2Permission::ReadContent);
        [$table, $ownerColumn, $identifierColumn] = $this->type($type);
        $parent = DB::table($table)->where('public_id', $publicId)->first();
        if ($parent === null) {
            throw $this->notFound();
        }

        return [
            'id' => $parent->public_id,
            'identifier' => $parent->{$identifierColumn},
            'status' => $parent->status,
            'is_legal' => property_exists($parent, 'is_legal') ? (bool) $parent->is_legal : false,
            'versions' => DB::table('content_versions')
                ->where($ownerColumn, $parent->id)
                ->select('content_versions.*')
                ->selectSub(
                    DB::table('content_version_assets as cva')
                        ->join(
                            'catalog_presentation_assets as a',
                            'a.id',
                            '=',
                            'cva.presentation_asset_id'
                        )
                        ->select('a.public_id')
                        ->whereColumn(
                            'cva.content_version_id',
                            'content_versions.id'
                        )
                        ->orderBy('cva.sort_order')
                        ->orderBy('cva.id')
                        ->limit(1),
                    'asset_public_id'
                )
                ->orderByDesc('version_number')
                ->get()
                ->map(fn (object $row): array => $this->version($row, true))
                ->all(),
        ];
    }

    /** @param array<string, mixed> $input @return array<string, mixed> */
    public function createVersion(
        V2AdminAuthorizationContext $context,
        string $type,
        string $publicId,
        array $input,
        string $idempotencyKey = ''
    ): array {
        $admin = $this->authorizer->authorizePermission(
            $context,
            V2Permission::ManageContent
        );
        [$table, $ownerColumn] = $this->type($type);

        return DB::transaction(function () use (
            $context,
            $type,
            $publicId,
            $input,
            $admin,
            $table,
            $ownerColumn,
            $idempotencyKey
        ): array {
            $claim = null;
            if ($type === 'notice' && $idempotencyKey !== '') {
                $claim = $this->claimNoticeMutation(
                    $admin,
                    $idempotencyKey,
                    ['action' => 'update', 'content_id' => $publicId, 'input' => $input]
                );
                if ($claim->replay) {
                    $data = $claim->record->response_data['data'] ?? null;
                    if (! is_array($data)) {
                        throw new \RuntimeException('Notice replay response is unavailable.');
                    }

                    return [...$data, 'idempotent_replay' => true];
                }
            }
            $parent = DB::table($table)->where('public_id', $publicId)
                ->lockForUpdate()->first();
            if ($parent === null) {
                throw $this->notFound();
            }
            if ($parent->status === 'archived') {
                throw $this->conflict('CONTENT_ARCHIVED');
            }
            $number = (int) DB::table('content_versions')
                ->where($ownerColumn, $parent->id)->max('version_number') + 1;
            $version = $this->createVersionRow(
                $type,
                $ownerColumn,
                (int) $parent->id,
                $number,
                $input,
                $admin
            );
            $this->auditContent(
                'content.version_created',
                $context,
                $type,
                $publicId,
                ['version_public_id' => $version['id'], 'version_number' => $number]
            );

            if ($claim !== null) {
                $this->idempotency->complete(
                    $claim->record,
                    'content_version',
                    $version['id'],
                    ['data' => $version]
                );
                DB::table('idempotency_records')->where('id', $claim->record->id)
                    ->update(['response_status' => 201]);
                $version['idempotent_replay'] = false;
            }

            return $version;
        }, 3);
    }

    /** @param array<string, mixed> $input @return array<string, mixed> */
    public function previewNotice(
        V2AdminAuthorizationContext $context,
        array $input
    ): array {
        $this->authorizer->authorizePermission($context, V2Permission::ManageContent);
        $start = $this->date($input['publish_start_at'] ?? null);
        $end = ($input['publish_end_at'] ?? null) === null
            ? null
            : $this->date($input['publish_end_at']);
        if ($end !== null && $end->lessThanOrEqualTo($start)) {
            throw $this->invalid('CONTENT_PUBLISH_PERIOD_INVALID');
        }
        try {
            $body = $this->sanitizer->sanitize(
                $this->string($input['body_html'] ?? null, 1, 100_000)
            );
        } catch (\RuntimeException) {
            throw $this->invalid('CONTENT_BODY_INVALID');
        }

        return [
            'title' => $this->string($input['title'] ?? null, 1, 191),
            'summary' => $this->nullableString($input['summary'] ?? null, 500),
            'body_html' => $body,
            'is_important' => ($input['is_important'] ?? false) === true,
            'asset_id' => $input['asset_id'] ?? null,
            'publish_start_at' => $start->utc()->toIso8601String(),
            'publish_end_at' => $end?->utc()->toIso8601String(),
        ];
    }

    /** @return array<string, mixed> */
    public function publish(
        V2AdminAuthorizationContext $context,
        string $type,
        string $publicId,
        string $versionPublicId
    ): array {
        $this->authorizer->authorizePermission($context, V2Permission::PublishContent);
        [$table, $ownerColumn] = $this->type($type);

        return DB::transaction(function () use (
            $context,
            $type,
            $publicId,
            $versionPublicId,
            $table,
            $ownerColumn
        ): array {
            $parent = DB::table($table)->where('public_id', $publicId)
                ->lockForUpdate()->first();
            if ($parent === null) {
                throw $this->notFound();
            }
            $isLegal = property_exists($parent, 'is_legal') && (bool) $parent->is_legal;
            $admin = $this->authorizer->authorizePermission(
                $context,
                V2Permission::PublishContent
            );
            if ($parent->status === 'archived') {
                throw $this->conflict('CONTENT_ARCHIVED');
            }
            $version = DB::table('content_versions')
                ->where('public_id', $versionPublicId)
                ->where($ownerColumn, $parent->id)
                ->lockForUpdate()
                ->first();
            if ($version === null) {
                throw $this->notFound();
            }
            if (! in_array($version->status, ['draft', 'published'], true)) {
                throw $this->conflict('CONTENT_VERSION_ALREADY_PUBLISHED');
            }
            $this->assertPublishable($type, $version);
            $now = now()->startOfSecond();
            if ($version->status === 'draft') {
                DB::table('content_versions')->where('id', $version->id)->update([
                    'status' => 'published',
                    'published_by_admin_id' => $admin->id,
                    'published_at' => V2DatabaseTimestamp::format($now),
                    'updated_at' => V2DatabaseTimestamp::format($now),
                ]);
            }
            DB::table($table)->where('id', $parent->id)->update([
                'status' => 'published',
                'published_version_id' => $version->id,
                'updated_at' => V2DatabaseTimestamp::format($now),
            ]);
            $this->auditContent(
                $isLegal ? 'content.legal_published' : 'content.published',
                $context,
                $type,
                $publicId,
                [
                    'version_public_id' => $versionPublicId,
                    'checksum_sha256' => $version->content_checksum,
                ]
            );

            return $this->contentDetail($context, $type, $publicId);
        }, 3);
    }

    /** @return array<string, mixed> */
    public function unpublish(
        V2AdminAuthorizationContext $context,
        string $type,
        string $publicId
    ): array {
        return $this->changeParentState($context, $type, $publicId, 'draft');
    }

    /** @return array<string, mixed> */
    public function archive(
        V2AdminAuthorizationContext $context,
        string $type,
        string $publicId
    ): array {
        return $this->changeParentState($context, $type, $publicId, 'archived');
    }

    /** @return array<string, mixed> */
    public function contactList(
        V2AdminAuthorizationContext $context,
        ?string $cursor,
        int $limit,
        ?string $status = null,
        ?string $email = null
    ): array {
        $this->authorizer->authorizePermission($context, V2Permission::ReadContact);
        $after = $this->cursor->decode($cursor);
        $limit = $this->limit($limit);
        if ($status !== null && ! array_key_exists($status, self::CONTACT_TRANSITIONS)) {
            throw $this->invalid('CONTACT_FILTER_INVALID');
        }
        $emailHashes = null;
        if ($email !== null && trim($email) !== '') {
            $normalizedEmail = $this->emails->normalize(trim($email));
            if (filter_var($normalizedEmail, FILTER_VALIDATE_EMAIL) === false) {
                throw $this->invalid('CONTACT_FILTER_INVALID');
            }
            $emailHashes = $this->contactEmailCorrelations($normalizedEmail);
        }
        $rows = DB::table('contact_inquiries')
            ->when($status !== null, fn (Builder $query) => $query->where('status', $status))
            ->when($emailHashes !== null, fn (Builder $query) =>
                $query->whereIn('email_correlation_hash', $emailHashes))
            ->when($after !== null, fn (Builder $query) => $query->where('id', '<', $after))
            ->orderByDesc('id')->limit($limit + 1)->get();
        $hasMore = $rows->count() > $limit;
        $items = $rows->take($limit)->map(function (object $row): array {
            $body = Crypt::decryptString($row->body_ciphertext);

            return [
                'id' => $row->public_id,
                'receipt_code' => $row->receipt_code,
                'status' => $row->status,
                'authenticated' => $row->user_id !== null,
                'name' => Crypt::decryptString($row->name_ciphertext),
                'email' => Crypt::decryptString($row->email_ciphertext),
                'phone' => $row->phone_ciphertext === null
                    ? null
                    : Crypt::decryptString($row->phone_ciphertext),
                'body_excerpt' => mb_substr($body, 0, 48),
                'received_at' => CarbonImmutable::parse($row->received_at)->toIso8601String(),
                'updated_at' => CarbonImmutable::parse($row->updated_at)->toIso8601String(),
            ];
        })->all();

        return [
            'items' => $items,
            'next_cursor' => $hasMore
                ? $this->cursor->encode((int) $rows->get($limit - 1)->id)
                : null,
        ];
    }

    /** @return array<string, mixed> */
    public function contactDetail(
        V2AdminAuthorizationContext $context,
        string $publicId
    ): array {
        $admin = $this->authorizer->authorizePermission($context, V2Permission::ReadContact);
        $contact = DB::table('contact_inquiries')->where('public_id', $publicId)->first();
        if ($contact === null) {
            throw $this->notFound('CONTACT_NOT_FOUND');
        }
        $this->auditContact('contact.viewed', $context, $admin, $publicId);
        $messages = DB::table('contact_reply_requests')
            ->where('contact_inquiry_id', $contact->id)
            ->select('public_id', 'message_ciphertext', 'created_at')->selectRaw("'admin' AS actor")
            ->unionAll(DB::table('contact_user_messages')
                ->where('contact_inquiry_id', $contact->id)
                ->select('public_id', 'message_ciphertext', 'created_at')->selectRaw("'user' AS actor"))
            ->orderBy('created_at')->orderBy('public_id')->get();
        $messageResult = static fn (object $row): array => [
            'id' => $row->public_id,
            'message' => Crypt::decryptString($row->message_ciphertext),
            'created_at' => CarbonImmutable::parse($row->created_at)->toIso8601String(),
        ];

        return [
            'id' => $contact->public_id,
            'receipt_code' => $contact->receipt_code,
            'status' => $contact->status,
            'authenticated' => $contact->user_id !== null,
            'name' => Crypt::decryptString($contact->name_ciphertext),
            'email' => Crypt::decryptString($contact->email_ciphertext),
            'phone' => $contact->phone_ciphertext === null
                ? null
                : Crypt::decryptString($contact->phone_ciphertext),
            'subject' => Crypt::decryptString($contact->subject_ciphertext),
            'body' => Crypt::decryptString($contact->body_ciphertext),
            'received_at' => CarbonImmutable::parse($contact->received_at)->toIso8601String(),
            'updated_at' => CarbonImmutable::parse($contact->updated_at)->toIso8601String(),
            'closed_at' => $contact->closed_at === null
                ? null
                : CarbonImmutable::parse($contact->closed_at)->toIso8601String(),
            'status_history' => DB::table('contact_status_histories')
                ->where('contact_inquiry_id', $contact->id)->orderBy('id')
                ->get(['from_status', 'to_status', 'reason_code', 'occurred_at'])
                ->map(static fn (object $row): array => [
                    'from_status' => $row->from_status,
                    'to_status' => $row->to_status,
                    'reason_code' => $row->reason_code,
                    'occurred_at' => CarbonImmutable::parse($row->occurred_at)->toIso8601String(),
                ])->all(),
            'internal_notes' => DB::table('contact_internal_notes')
                ->where('contact_inquiry_id', $contact->id)->orderBy('id')
                ->get(['note_ciphertext', 'created_at'])
                ->map(static fn (object $row): array => [
                    'note' => Crypt::decryptString($row->note_ciphertext),
                    'created_at' => CarbonImmutable::parse($row->created_at)->toIso8601String(),
                ])->all(),
            'reply_requests' => $messages->where('actor', 'admin')->values()->map($messageResult)->all(),
            'user_messages' => $messages->where('actor', 'user')->values()->map($messageResult)->all(),
        ];
    }

    /** @return array<string, mixed> */
    public function updateContactStatus(
        V2AdminAuthorizationContext $context,
        string $publicId,
        string $toStatus,
        string $reasonCode,
        string $idempotencyKey = ''
    ): array {
        $admin = $this->authorizer->authorizePermission($context, V2Permission::ManageContact);
        if (! preg_match('/\A[a-z][a-z0-9_.:-]{0,63}\z/', $reasonCode)) {
            throw $this->invalid('CONTACT_STATUS_INVALID');
        }

        return DB::transaction(function () use (
            $context,
            $publicId,
            $toStatus,
            $reasonCode,
            $admin,
            $idempotencyKey
        ): array {
            $claim = $this->claimContactMutation($admin, $idempotencyKey, [
                'action' => 'status',
                'contact_id' => $publicId,
                'status' => $toStatus,
                'reason_code' => $reasonCode,
            ]);
            if ($claim?->replay === true) {
                return $this->contactReplay($claim);
            }
            $contact = DB::table('contact_inquiries')->where('public_id', $publicId)
                ->lockForUpdate()->first();
            if ($contact === null) {
                throw $this->notFound('CONTACT_NOT_FOUND');
            }
            if (! in_array($toStatus, self::CONTACT_TRANSITIONS[$contact->status] ?? [], true)) {
                throw $this->conflict('CONTACT_STATUS_TRANSITION_INVALID');
            }
            $now = now()->startOfSecond();
            DB::table('contact_inquiries')->where('id', $contact->id)->update([
                'status' => $toStatus,
                'assigned_admin_id' => $admin->id,
                'closed_at' => $toStatus === 'closed' ? V2DatabaseTimestamp::format($now) : null,
                'updated_at' => V2DatabaseTimestamp::format($now),
            ]);
            $this->contactHistory(
                (int) $contact->id,
                $contact->status,
                $toStatus,
                $admin,
                $reasonCode,
                $context->requestId,
                $now
            );
            $this->auditContact('contact.status_changed', $context, $admin, $publicId, [
                'from_status' => $contact->status,
                'to_status' => $toStatus,
                'reason_code' => $reasonCode,
            ]);

            $result = [
                'id' => $publicId,
                'status' => $toStatus,
                'updated_at' => CarbonImmutable::parse($now)->toIso8601String(),
            ];
            $this->completeContactMutation($claim, $publicId, $result);

            return [...$result, 'idempotent_replay' => false];
        }, 3);
    }

    /** @return array<string, mixed> */
    public function addInternalNote(
        V2AdminAuthorizationContext $context,
        string $publicId,
        string $note
    ): array {
        $admin = $this->authorizer->authorizePermission($context, V2Permission::ManageContact);
        $note = trim($note);
        if ($note === '' || mb_strlen($note) > 5000) {
            throw $this->invalid('CONTACT_NOTE_INVALID');
        }

        return DB::transaction(function () use ($context, $publicId, $note, $admin): array {
            $contact = DB::table('contact_inquiries')->where('public_id', $publicId)
                ->lockForUpdate()->first();
            if ($contact === null) {
                throw $this->notFound('CONTACT_NOT_FOUND');
            }
            $now = now()->startOfSecond();
            DB::table('contact_internal_notes')->insert([
                'contact_inquiry_id' => $contact->id,
                'admin_id' => $admin->id,
                'note_ciphertext' => Crypt::encryptString($note),
                'request_id' => $context->requestId,
                'created_at' => V2DatabaseTimestamp::format($now),
            ]);
            $this->auditContact('contact.internal_note_added', $context, $admin, $publicId);

            return ['id' => $publicId, 'recorded' => true];
        }, 3);
    }

    /** @return array<string, mixed> */
    public function requestReply(
        V2AdminAuthorizationContext $context,
        string $publicId,
        string $message,
        string $idempotencyKey = ''
    ): array {
        $admin = $this->authorizer->authorizePermission($context, V2Permission::ManageContact);
        $message = trim($message);
        if ($message === '' || mb_strlen($message) > 5000) {
            throw $this->invalid('CONTACT_REPLY_INVALID');
        }

        return DB::transaction(function () use (
            $context,
            $publicId,
            $message,
            $admin,
            $idempotencyKey
        ): array {
            $claim = $this->claimContactMutation($admin, $idempotencyKey, [
                'action' => 'reply',
                'contact_id' => $publicId,
                'message' => $message,
            ]);
            if ($claim?->replay === true) {
                return $this->contactReplay($claim);
            }
            $contact = DB::table('contact_inquiries')->where('public_id', $publicId)
                ->lockForUpdate()->first();
            if ($contact === null) {
                throw $this->notFound('CONTACT_NOT_FOUND');
            }
            if ($contact->status === 'closed') {
                throw $this->conflict('CONTACT_CLOSED');
            }
            $replyPublicId = (string) Str::uuid7();
            $now = now()->startOfSecond();
            DB::table('contact_reply_requests')->insert([
                'public_id' => $replyPublicId,
                'contact_inquiry_id' => $contact->id,
                'requested_by_admin_id' => $admin->id,
                'message_ciphertext' => Crypt::encryptString($message),
                'request_id' => $context->requestId,
                'created_at' => V2DatabaseTimestamp::format($now),
            ]);
            if ($contact->status !== 'replied') {
                DB::table('contact_inquiries')->where('id', $contact->id)->update([
                    'status' => 'replied',
                    'assigned_admin_id' => $admin->id,
                    'updated_at' => V2DatabaseTimestamp::format($now),
                ]);
                $this->contactHistory(
                    (int) $contact->id,
                    $contact->status,
                    'replied',
                    $admin,
                    'reply_requested',
                    $context->requestId,
                    $now
                );
            }
            $this->outbox->enqueue(
                'contact.notification',
                'contact_inquiry',
                $publicId,
                'contact.reply.email.requested',
                [
                    'contact_public_id' => $publicId,
                    'reply_public_id' => $replyPublicId,
                ],
                'contact.reply.email.requested:'.$replyPublicId
            );
            $this->auditContact('contact.reply_requested', $context, $admin, $publicId);

            $result = ['id' => $replyPublicId, 'status' => 'queued'];
            $this->completeContactMutation($claim, $replyPublicId, $result);

            return [...$result, 'idempotent_replay' => false];
        }, 3);
    }

    /** @return array<string, mixed> */
    private function changeParentState(
        V2AdminAuthorizationContext $context,
        string $type,
        string $publicId,
        string $target
    ): array {
        $this->authorizer->authorizePermission($context, V2Permission::PublishContent);
        [$table] = $this->type($type);

        return DB::transaction(function () use ($context, $type, $publicId, $target, $table): array {
            $parent = DB::table($table)->where('public_id', $publicId)
                ->lockForUpdate()->first();
            if ($parent === null) {
                throw $this->notFound();
            }
            $isLegal = property_exists($parent, 'is_legal') && (bool) $parent->is_legal;
            $this->authorizer->authorizePermission(
                $context,
                V2Permission::PublishContent
            );
            if ($parent->status === 'archived') {
                throw $this->conflict('CONTENT_ARCHIVED');
            }
            if ($table === 'content_banners' && $target === 'archived') {
                $this->assertRemovableBanner($parent);
            }
            DB::table($table)->where('id', $parent->id)->update([
                'status' => $target,
                'published_version_id' => null,
                'updated_at' => V2DatabaseTimestamp::format(now()->startOfSecond()),
            ]);
            $this->auditContent(
                $isLegal && $target === 'archived'
                    ? 'content.legal_archived'
                    : 'content.'.$target,
                $context,
                $type,
                $publicId
            );

            return $this->contentDetail($context, $type, $publicId);
        }, 3);
    }

    /**
     * @param array<string, mixed> $input
     * @return array<string, mixed>
     */
    private function createVersionRow(
        string $type,
        string $ownerColumn,
        int $ownerId,
        int $versionNumber,
        array $input,
        Admin $admin
    ): array {
        $title = $this->string($input['title'] ?? null, 1, 191);
        $bannerCategory = null;
        $pageCategory = null;
        if ($type === 'banner' && array_key_exists('category_id', $input)) {
            $categoryPublicId = $this->uuid(
                $input['category_id'],
                'BANNER_CATEGORY_INVALID'
            );
            $bannerCategory = DB::table('content_banner_categories')
                ->where('public_id', $categoryPublicId)->first();
            if ($bannerCategory === null) {
                throw $this->notFound('BANNER_CATEGORY_NOT_FOUND');
            }
        }
        if ($type === 'static-page' && array_key_exists('category_id', $input)) {
            $categoryPublicId = $this->uuid($input['category_id'], 'PAGE_CATEGORY_INVALID');
            $pageCategory = DB::table('content_page_categories')->where('public_id', $categoryPublicId)->first();
            if ($pageCategory === null) {
                throw $this->notFound('PAGE_CATEGORY_NOT_FOUND');
            }
        }
        $summary = $this->nullableString($input['summary'] ?? null, 500);
        try {
            $body = $type === 'banner'
                ? null
                : $this->sanitizer->sanitize(
                    $this->string($input['body_html'] ?? null, 1, 100_000)
                );
        } catch (\RuntimeException) {
            throw $this->invalid('CONTENT_BODY_INVALID');
        }
        $link = $type === 'banner'
            ? $this->safeLink($input['link_url'] ?? null)
            : null;
        $showOnTop = $type === 'banner' && ($input['show_on_top'] ?? false) === true;
        $sortOrder = $this->integer($input['sort_order'] ?? 0, 0, 1_000_000);
        $important = $type === 'notice' && ($input['is_important'] ?? false) === true;
        $start = $this->date($input['publish_start_at'] ?? null);
        $end = ($input['publish_end_at'] ?? null) === null
            ? null
            : $this->date($input['publish_end_at']);
        if ($end !== null && $end->lessThanOrEqualTo($start)) {
            throw $this->invalid('CONTENT_PUBLISH_PERIOD_INVALID');
        }
        $checksum = hash('sha256', json_encode([
            'title' => $title,
            'summary' => $summary,
            'body_html' => $body,
            'link_url' => $link,
            'show_on_top' => $showOnTop,
            'sort_order' => $sortOrder,
            'is_important' => $important,
            'publish_start_at' => $start->utc()->format('Y-m-d\TH:i:s\Z'),
            'publish_end_at' => $end?->utc()->format('Y-m-d\TH:i:s\Z'),
            'banner_category_id' => $bannerCategory?->public_id,
            'page_category_id' => $pageCategory?->public_id,
        ], JSON_THROW_ON_ERROR | JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE));
        $now = now()->startOfSecond();
        $attributes = [
            'public_id' => (string) Str::uuid7(),
            $ownerColumn => $ownerId,
            'banner_category_id' => $bannerCategory?->id,
            'page_category_id' => $pageCategory?->id,
            'version_number' => $versionNumber,
            'status' => 'draft',
            'title' => $title,
            'summary' => $summary,
            'body_html' => $body,
            'link_url' => $link,
            'show_on_top' => $showOnTop,
            'sort_order' => $sortOrder,
            'is_important' => $important,
            'publish_start_at' => $start,
            'publish_end_at' => $end,
            'content_checksum' => $checksum,
            'created_by_admin_id' => $admin->id,
            'created_at' => $now,
            'updated_at' => $now,
        ];
        $id = DB::table('content_versions')->insertGetId([
            ...$attributes,
            'publish_start_at' => V2DatabaseTimestamp::format($start),
            'publish_end_at' => V2DatabaseTimestamp::format($end),
            'created_at' => V2DatabaseTimestamp::format($now),
            'updated_at' => V2DatabaseTimestamp::format($now),
        ]);
        $assetPublicId = $input['asset_id'] ?? null;
        if ($assetPublicId !== null) {
            if (! is_string($assetPublicId) || ! Str::isUuid($assetPublicId)) {
                throw $this->invalid('CONTENT_ASSET_INVALID');
            }
            $asset = DB::table('catalog_presentation_assets')
                ->where('public_id', $assetPublicId)->first();
            if ($asset === null || $asset->media_type !== 'image') {
                throw $this->invalid('CONTENT_ASSET_INVALID');
            }
            if ($type === 'banner' && DB::table('content_banners')->where('id', $ownerId)->value('exchange_only')) {
                if (DB::scalar('SELECT game_image_in_use(?)', [$asset->id])) {
                    throw $this->conflict('BANNER_CLASSIFICATION_IMMUTABLE');
                }
            }
            DB::table('content_version_assets')->insert([
                'content_version_id' => $id,
                'presentation_asset_id' => $asset->id,
                'usage_type' => $type === 'notice' ? 'thumbnail' : 'image',
                'sort_order' => 0,
                'created_at' => V2DatabaseTimestamp::format($now),
                'updated_at' => V2DatabaseTimestamp::format($now),
            ]);
        }

        return $this->version((object) [
            'id' => $id,
            ...$attributes,
            'asset_public_id' => $assetPublicId,
        ], true);
    }

    /** @param array<string, mixed> $input @return array<string, mixed> */
    private function bannerInput(array $input, bool $assetRequired): array
    {
        $required = $assetRequired
            ? ['category_id', 'title', 'asset_id']
            : ['category_id', 'title'];
        $this->assertFields(
            $input,
            ['category_id', 'title', 'asset_id', 'show_on_top', 'link_url', 'external_id', 'exchange_only'],
            $required
        );
        if (array_key_exists('exchange_only', $input) && ! is_bool($input['exchange_only'])) {
            throw $this->invalid('BANNER_INPUT_INVALID');
        }
        $showOnTop = $input['show_on_top'] ?? false;
        if (! is_bool($showOnTop)) {
            throw $this->invalid('BANNER_TOP_VISIBILITY_INVALID');
        }
        $linkUrl = $showOnTop ? $this->safeLink($input['link_url'] ?? null) : null;
        if ($showOnTop && $linkUrl === null) {
            throw $this->invalid('BANNER_TOP_LINK_REQUIRED');
        }

        return [
            ...(array_key_exists('external_id', $input) ? [
                'external_id' => V2ExternalId::normalize($input['external_id'], $this->invalid('BANNER_EXTERNAL_ID_INVALID')),
            ] : []),
            ...(array_key_exists('exchange_only', $input) ? ['exchange_only' => $input['exchange_only']] : []),
            'category_id' => $this->uuid($input['category_id'], 'BANNER_CATEGORY_INVALID'),
            'title' => $this->plainText($input['title'], 1, 191),
            'asset_id' => array_key_exists('asset_id', $input) && $input['asset_id'] !== null
                ? $this->uuid($input['asset_id'], 'BANNER_ASSET_INVALID')
                : null,
            'show_on_top' => $showOnTop,
            'link_url' => $linkUrl,
        ];
    }

    /** @param array<string, mixed> $input @return array<string, mixed> */
    private function pageInput(array $input): array
    {
        $this->assertFields(
            $input,
            [
                'category_id', 'title', 'body_html', 'slug', 'visibility',
                'show_in_footer', 'footer_sort_order',
            ],
            ['category_id', 'title', 'body_html', 'slug', 'visibility']
        );
        $slug = trim(trim((string) $input['slug']), '/');
        $showInFooter = null;
        if (array_key_exists('show_in_footer', $input)) {
            if (! is_bool($input['show_in_footer'])) {
                throw $this->invalid('PAGE_FOOTER_VISIBILITY_INVALID');
            }
            $showInFooter = $input['show_in_footer'];
        }
        $footerSortOrder = array_key_exists('footer_sort_order', $input)
            ? $this->integer($input['footer_sort_order'], 0, 1_000_000)
            : null;

        return [
            'category_id' => $this->uuid($input['category_id'], 'PAGE_CATEGORY_INVALID'),
            'title' => $this->plainText($input['title'], 1, 191),
            'body_html' => $this->string($input['body_html'], 1, 100_000),
            'slug' => $this->identifier($slug),
            'visibility' => $this->pageVisibility($input['visibility']),
            'show_in_footer' => $showInFooter,
            'footer_sort_order' => $footerSortOrder,
        ];
    }

    /** @param array<string, mixed> $payload @return array<string, mixed> */
    private function pageVersionInput(array $payload, int $defaultSortOrder = 0): array
    {
        return [
            'category_id' => $payload['category_id'], 'title' => $payload['title'],
            'body_html' => $payload['body_html'], 'publish_start_at' => now()->startOfSecond()->toIso8601String(),
            'publish_end_at' => null,
            'sort_order' => $payload['footer_sort_order'] ?? $defaultSortOrder,
        ];
    }

    /** @param array<string, mixed> $input @return array<string, string> */
    public function previewManagedPage(
        V2AdminAuthorizationContext $context,
        array $input
    ): array {
        $this->authorizer->authorizePermission($context, V2Permission::ManageContent);
        $this->assertFields($input, ['title', 'body_html'], ['title', 'body_html']);
        try {
            $body = $this->sanitizer->sanitize(
                $this->string($input['body_html'], 1, 100_000)
            );
        } catch (\RuntimeException) {
            throw $this->invalid('CONTENT_BODY_INVALID');
        }

        return [
            'title' => $this->plainText($input['title'], 1, 191),
            'body_html' => $body,
        ];
    }

    private function pageVisibility(mixed $value): string
    {
        if (! is_string($value) || ! in_array($value, ['visible', 'hidden'], true)) {
            throw $this->invalid('PAGE_VISIBILITY_INVALID');
        }
        return $value;
    }

    private function applyPageVisibility(int $parentId, int $versionId, string $visibility, Admin $admin): void
    {
        $now = now()->startOfSecond();
        if ($visibility === 'visible') {
            DB::table('content_versions')->where('id', $versionId)->update([
                'status' => 'published', 'published_by_admin_id' => $admin->id,
                'published_at' => V2DatabaseTimestamp::format($now), 'updated_at' => V2DatabaseTimestamp::format($now),
            ]);
            DB::table('content_static_pages')->where('id', $parentId)->update([
                'status' => 'published', 'published_version_id' => $versionId, 'updated_at' => V2DatabaseTimestamp::format($now),
            ]);
            return;
        }
        DB::table('content_static_pages')->where('id', $parentId)->update([
            'status' => 'draft', 'published_version_id' => null, 'updated_at' => V2DatabaseTimestamp::format($now),
        ]);
    }

    /** @return list<string> */
    private function managedPageColumns(): array
    {
        return [
            'page.id as internal_cursor', 'page.public_id', 'page.slug', 'page.status',
            'page.show_in_footer',
            'page.created_at', 'page.updated_at', 'version.public_id as version_public_id',
            'version.version_number', 'version.title', 'version.body_html', 'version.sort_order',
            'category.public_id as category_public_id', 'category.name as category_name',
            'category.is_visible as category_is_visible', 'category.created_at as category_created_at',
        ];
    }

    /** @return array<string, mixed> */
    private function managedPageByPublicId(string $publicId): array
    {
        $latest = DB::table('content_versions')->select('static_page_id')
            ->selectRaw('MAX(version_number) AS version_number')->whereNotNull('static_page_id')->groupBy('static_page_id');
        $row = DB::table('content_static_pages as page')
            ->joinSub($latest, 'latest_number', fn ($join) => $join->on('latest_number.static_page_id', '=', 'page.id'))
            ->join('content_versions as version', function ($join): void {
                $join->on('version.static_page_id', '=', 'page.id')->on('version.version_number', '=', 'latest_number.version_number');
            })
            ->leftJoin('content_page_categories as category', 'category.id', '=', 'version.page_category_id')
            ->where('page.public_id', $publicId)->first($this->managedPageColumns());
        if ($row === null) {
            throw $this->notFound('PAGE_NOT_FOUND');
        }
        return $this->managedPageResult($row);
    }

    /** @return array<string, mixed> */
    private function managedPageResult(object $row): array
    {
        return [
            'id' => $row->public_id, 'slug' => $row->slug, 'title' => $row->title,
            'body_html' => $row->body_html, 'visibility' => $row->status === 'published' ? 'visible' : 'hidden',
            'show_in_footer' => (bool) $row->show_in_footer,
            'footer_sort_order' => (int) $row->sort_order,
            'category' => $row->category_public_id === null ? null : [
                'id' => $row->category_public_id, 'name' => $row->category_name,
                'visibility' => $row->category_is_visible ? 'visible' : 'hidden',
                'created_at' => CarbonImmutable::parse($row->category_created_at)->toIso8601String(),
            ],
            'version_id' => $row->version_public_id, 'version_number' => (int) $row->version_number,
            'created_at' => CarbonImmutable::parse($row->created_at)->toIso8601String(),
            'updated_at' => CarbonImmutable::parse($row->updated_at)->toIso8601String(),
        ];
    }

    /** @param array<string, mixed> $payload @return array<string, mixed> */
    private function bannerVersionInput(array $payload): array
    {
        return [
            'title' => $payload['title'],
            'category_id' => $payload['category_id'],
            'asset_id' => $payload['asset_id'],
            'link_url' => $payload['link_url'],
            'show_on_top' => $payload['show_on_top'],
            'sort_order' => 0,
            'publish_start_at' => now()->startOfSecond()->toIso8601String(),
            'publish_end_at' => null,
        ];
    }

    /** @return array<string, mixed> */
    public function managedBannerDetail(V2AdminAuthorizationContext $context, string $publicId): array
    {
        $this->authorizer->authorizePermission($context, V2Permission::ReadContent);
        $this->uuid($publicId);

        return $this->managedBannerByPublicId($publicId);
    }

    private function assertRemovableBanner(object $parent): void
    {
        if ($parent->status !== 'archived' && $parent->external_id !== null
            && DB::scalar('SELECT game_live_prize(?,NULL)', [$parent->external_id])) {
            throw $this->conflict('BANNER_CLASSIFICATION_IMMUTABLE');
        }
    }

    private function bannerExternalIdMutation(callable $mutation): array
    {
        try {
            return $mutation();
        } catch (QueryException $exception) {
            if ($exception->getCode() === 'P0001' && (
                str_contains($exception->getMessage(), 'Game prize cannot be exchange only')
                || str_contains($exception->getMessage(), 'Game prize classification is immutable')
                || str_contains($exception->getMessage(), 'Game requires this physical image')
            )) {
                throw $this->conflict('BANNER_CLASSIFICATION_IMMUTABLE');
            }
            if ($exception->getCode() === '23505' && str_contains($exception->getMessage(), 'content_banners_external_id_active_unique')) {
                throw $this->conflict('BANNER_EXTERNAL_ID_CONFLICT');
            }
            throw $exception;
        }
    }

    public function prizeLibraryEntries(array $externalIds, bool $lock): array
    {
        $banners = DB::table('content_banners')->whereIn('external_id', $externalIds)
            ->where('status', '<>', 'archived')->orderBy('id')
            ->when($lock, fn ($query) => $query->sharedLock())->get();
        $versions = DB::table('content_versions')->whereIn('banner_id', $banners->pluck('id'))
            ->whereRaw('version_number = (SELECT MAX(current.version_number) FROM content_versions current WHERE current.banner_id = content_versions.banner_id)')
            ->orderBy('id')->when($lock, fn ($query) => $query->sharedLock())->get()->keyBy('banner_id');
        $links = DB::table('content_version_assets')->whereIn('content_version_id', $versions->pluck('id'))
            ->where('usage_type', 'image')->orderBy('id')->when($lock, fn ($query) => $query->sharedLock())->get()->keyBy('content_version_id');
        $assets = DB::table('catalog_presentation_assets')->whereIn('id', $links->pluck('presentation_asset_id'))
            ->orderBy('id')->when($lock, fn ($query) => $query->sharedLock())->get()->keyBy('id');
        $entries = [];
        foreach ($banners as $banner) {
            $version = $versions->get($banner->id);
            $link = $version === null ? null : $links->get($version->id);
            $asset = $link === null ? null : $assets->get($link->presentation_asset_id);
            $entries[$banner->external_id] = ['banner' => $banner, 'version' => $version, 'asset' => $asset];
        }

        return $entries;
    }

    private function managedBannerByPublicId(string $publicId): array
    {
        $latest = DB::table('content_versions')
            ->select('banner_id')->selectRaw('MAX(version_number) AS version_number')
            ->whereNotNull('banner_id')->groupBy('banner_id');
        $row = DB::table('content_banners as banner')
            ->joinSub($latest, 'latest_number', function ($join): void {
                $join->on('latest_number.banner_id', '=', 'banner.id');
            })
            ->join('content_versions as version', function ($join): void {
                $join->on('version.banner_id', '=', 'banner.id')
                    ->on('version.version_number', '=', 'latest_number.version_number');
            })
            ->join('content_banner_categories as category', 'category.id', '=', 'version.banner_category_id')
            ->join('content_version_assets as link', function ($join): void {
                $join->on('link.content_version_id', '=', 'version.id')
                    ->where('link.usage_type', '=', 'image');
            })
            ->join('catalog_presentation_assets as asset', 'asset.id', '=', 'link.presentation_asset_id')
            ->where('banner.public_id', $publicId)
            ->where('banner.status', '<>', 'archived')
            ->first([
                'banner.id as internal_cursor',
                'banner.public_id',
                'banner.external_id', 'banner.exchange_only',
                'banner.status',
                'banner.created_at',
                'banner.updated_at',
                'version.public_id as version_public_id',
                'version.version_number',
                'version.title',
                'version.show_on_top',
                'version.link_url',
                'category.public_id as category_public_id',
                'category.name as category_name',
                'asset.public_id as asset_public_id',
            ]);
        if ($row === null) {
            throw $this->notFound('BANNER_NOT_FOUND');
        }

        return $this->managedBanner($row);
    }

    /** @return array<string, mixed> */
    private function managedBanner(object $row): array
    {
        return [
            'external_id' => $row->external_id,
            'exchange_only' => (bool) $row->exchange_only,
            'id' => $row->public_id,
            'title' => $row->title,
            'status' => $row->status,
            'show_on_top' => (bool) $row->show_on_top,
            'link_url' => $row->link_url,
            'category' => [
                'id' => $row->category_public_id,
                'name' => $row->category_name,
            ],
            'asset' => [
                'id' => $row->asset_public_id,
                'public_url' => $this->bannerAssetPublicUrl($row->asset_public_id),
            ],
            'version_id' => $row->version_public_id,
            'version_number' => (int) $row->version_number,
            'created_at' => CarbonImmutable::parse($row->created_at)->toIso8601String(),
            'updated_at' => CarbonImmutable::parse($row->updated_at)->toIso8601String(),
        ];
    }

    private function bannerAssetPublicPath(string $publicId): string
    {
        return '/api/v2/content/assets/'.$publicId;
    }

    private function bannerAssetPublicUrl(string $publicId): string
    {
        $origin = rtrim((string) config('v2_identity.origins.user'), '/');
        $components = parse_url($origin);
        if (filter_var($origin, FILTER_VALIDATE_URL) === false
            || ! is_array($components)
            || ! in_array($components['scheme'] ?? null, ['http', 'https'], true)
            || ! isset($components['host'])
            || isset($components['user'])
            || isset($components['pass'])
            || isset($components['query'])
            || isset($components['fragment'])
            || (($components['path'] ?? '') !== '')
        ) {
            throw new \RuntimeException('V2 public origin is not configured.');
        }

        return $origin.$this->bannerAssetPublicPath($publicId);
    }

    private function assertPublishable(string $type, object $version): void
    {
        if ($version->publish_end_at !== null && CarbonImmutable::parse(
            $version->publish_end_at
        )->lessThanOrEqualTo(CarbonImmutable::parse($version->publish_start_at))) {
            throw $this->invalid('CONTENT_PUBLISH_PERIOD_INVALID');
        }
        $asset = DB::table('content_version_assets as cva')
            ->join('catalog_presentation_assets as a', 'a.id', '=', 'cva.presentation_asset_id')
            ->where('cva.content_version_id', $version->id)
            ->where('a.media_type', 'image')
            ->where('a.is_public', true)
            ->exists();
        if ($type === 'banner' && ! $asset) {
            throw $this->invalid('CONTENT_PUBLIC_ASSET_REQUIRED');
        }
        if (DB::table('content_version_assets')->where('content_version_id', $version->id)->exists()
            && ! $asset) {
            throw $this->invalid('CONTENT_ASSET_NOT_PUBLIC');
        }
    }

    /** @return array<string, mixed> */
    private function version(object $row, bool $admin): array
    {
        $result = [
            'id' => $row->public_id,
            'version_number' => (int) $row->version_number,
            'status' => $row->status,
            'title' => $row->title,
            'summary' => $row->summary,
            'body_html' => $row->body_html,
            'link_url' => $row->link_url,
            'sort_order' => (int) $row->sort_order,
            'is_important' => (bool) $row->is_important,
            'publish_start_at' => CarbonImmutable::parse($row->publish_start_at)
                ->toIso8601String(),
            'publish_end_at' => $row->publish_end_at === null
                ? null
                : CarbonImmutable::parse($row->publish_end_at)->toIso8601String(),
            'checksum_sha256' => $row->content_checksum,
        ];
        if ($admin) {
            $result['asset_id'] = property_exists($row, 'asset_public_id')
                ? $row->asset_public_id
                : DB::table('content_version_assets as cva')
                    ->join(
                        'catalog_presentation_assets as a',
                        'a.id',
                        '=',
                        'cva.presentation_asset_id'
                    )
                    ->where('cva.content_version_id', $row->id)
                    ->value('a.public_id');
            $publishedAt = property_exists($row, 'published_at')
                ? $row->published_at
                : null;
            $result['published_at'] = $publishedAt === null
                ? null
                : CarbonImmutable::parse($publishedAt)->toIso8601String();
        }

        return $result;
    }

    /** @return array<string, mixed>|null */
    private function latestVersion(object $row): ?array
    {
        if ($row->latest_version_public_id === null) {
            return null;
        }

        return [
            'id' => $row->latest_version_public_id,
            'version_number' => (int) $row->latest_version_number,
            'status' => $row->latest_version_status,
            'title' => $row->latest_title,
            'summary' => $row->latest_summary,
            'body_html' => $row->latest_body_html,
            'link_url' => $row->latest_link_url,
            'sort_order' => (int) $row->latest_sort_order,
            'is_important' => (bool) $row->latest_is_important,
            'publish_start_at' => CarbonImmutable::parse($row->latest_publish_start_at)
                ->toIso8601String(),
            'publish_end_at' => $row->latest_publish_end_at === null
                ? null
                : CarbonImmutable::parse($row->latest_publish_end_at)->toIso8601String(),
            'checksum_sha256' => $row->latest_content_checksum,
            'asset_id' => $row->latest_asset_public_id,
            'published_at' => $row->latest_published_at === null
                ? null
                : CarbonImmutable::parse($row->latest_published_at)->toIso8601String(),
        ];
    }

    /** @param array<string, mixed> $request */
    private function claimNoticeMutation(
        Admin $admin,
        string $idempotencyKey,
        array $request
    ): V2IdempotencyClaim {
        try {
            return $this->idempotency->claim(
                'content_notice_mutation',
                'admin',
                $admin->public_id,
                $idempotencyKey,
                $request
            );
        } catch (V2PointException $exception) {
            throw match ($exception->getMessage()) {
                'IDEMPOTENCY_KEY_REUSED' => $this->conflict(
                    'CONTENT_IDEMPOTENCY_KEY_REUSED'
                ),
                'IDEMPOTENCY_REQUEST_IN_PROGRESS' => new V2ContentContactException(
                    'CONTENT_IDEMPOTENCY_REQUEST_IN_PROGRESS',
                    409,
                    'The Content request is still in progress.',
                    true
                ),
                default => $this->invalid('CONTENT_IDEMPOTENCY_KEY_INVALID'),
            };
        }
    }

    /** @param array<string, mixed> $request */
    private function claimBannerMutation(
        Admin $admin,
        string $idempotencyKey,
        array $request
    ): V2IdempotencyClaim {
        try {
            return $this->idempotency->claim(
                'content_banner_mutation',
                'admin',
                $admin->public_id,
                $idempotencyKey,
                $request
            );
        } catch (V2PointException $exception) {
            throw match ($exception->getMessage()) {
                'IDEMPOTENCY_KEY_REUSED' => $this->conflict(
                    'BANNER_IDEMPOTENCY_KEY_REUSED'
                ),
                'IDEMPOTENCY_REQUEST_IN_PROGRESS' => new V2ContentContactException(
                    'BANNER_IDEMPOTENCY_REQUEST_IN_PROGRESS',
                    409,
                    'The Banner request is still in progress.',
                    true
                ),
                default => $this->invalid('BANNER_IDEMPOTENCY_KEY_INVALID'),
            };
        }
    }

    /** @param array<string, mixed> $request */
    private function claimPageMutation(Admin $admin, string $idempotencyKey, array $request): V2IdempotencyClaim
    {
        try {
            return $this->idempotency->claim('content_page_mutation', 'admin', $admin->public_id, $idempotencyKey, $request);
        } catch (V2PointException $exception) {
            throw match ($exception->getMessage()) {
                'IDEMPOTENCY_KEY_REUSED' => $this->conflict('PAGE_IDEMPOTENCY_KEY_REUSED'),
                'IDEMPOTENCY_REQUEST_IN_PROGRESS' => new V2ContentContactException('PAGE_IDEMPOTENCY_REQUEST_IN_PROGRESS', 409, 'The Page request is still in progress.', true),
                default => $this->invalid('PAGE_IDEMPOTENCY_KEY_INVALID'),
            };
        }
    }

    /** @return array<string, mixed> */
    private function pageReplay(V2IdempotencyClaim $claim): array
    {
        $data = $claim->record->response_data['data'] ?? null;
        if (! is_array($data)) {
            throw new \RuntimeException('Page replay response is unavailable.');
        }
        return [...$data, 'idempotent_replay' => true];
    }

    /** @param array<string, mixed> $result */
    private function completePageMutation(V2IdempotencyClaim $claim, string $type, string $id, array $result, int $status = 200): void
    {
        $this->idempotency->complete($claim->record, $type, $id, ['data' => $result]);
        DB::table('idempotency_records')->where('id', $claim->record->id)->update(['response_status' => $status]);
    }

    /** @return array<string, mixed> */
    private function bannerReplay(V2IdempotencyClaim $claim): array
    {
        $data = $claim->record->response_data['data'] ?? null;
        if (! is_array($data)) {
            throw new \RuntimeException('Banner replay response is unavailable.');
        }
        if (isset($data['asset']) && is_array($data['asset'])
            && isset($data['asset']['id']) && is_string($data['asset']['id'])) {
            $data['asset']['public_url'] = $this->bannerAssetPublicUrl($data['asset']['id']);
        }
        if (array_key_exists('public_url', $data)
            && isset($data['id']) && is_string($data['id'])) {
            $data['public_url'] = $this->bannerAssetPublicUrl($data['id']);
        }

        return [...$data, 'idempotent_replay' => true];
    }

    /** @param array<string, mixed> $result */
    private function completeBannerMutation(
        V2IdempotencyClaim $claim,
        string $resourceType,
        string $resourcePublicId,
        array $result,
        int $status = 200
    ): void {
        $this->idempotency->complete(
            $claim->record,
            $resourceType,
            $resourcePublicId,
            ['data' => $result]
        );
        DB::table('idempotency_records')->where('id', $claim->record->id)->update([
            'response_status' => $status,
        ]);
    }

    /** @param array<string, mixed> $request */
    private function claimContactMutation(
        Admin $admin,
        string $idempotencyKey,
        array $request
    ): ?V2IdempotencyClaim {
        if ($idempotencyKey === '') {
            return null;
        }
        try {
            return $this->idempotency->claim(
                'contact_mutation',
                'admin',
                $admin->public_id,
                $idempotencyKey,
                $request
            );
        } catch (V2PointException $exception) {
            throw match ($exception->getMessage()) {
                'IDEMPOTENCY_KEY_REUSED' => $this->conflict(
                    'CONTACT_IDEMPOTENCY_KEY_REUSED'
                ),
                'IDEMPOTENCY_REQUEST_IN_PROGRESS' => new V2ContentContactException(
                    'CONTACT_IDEMPOTENCY_REQUEST_IN_PROGRESS',
                    409,
                    'The Contact request is still in progress.',
                    true
                ),
                default => $this->invalid('CONTACT_IDEMPOTENCY_KEY_INVALID'),
            };
        }
    }

    /** @return array<string, mixed> */
    private function contactReplay(V2IdempotencyClaim $claim): array
    {
        $data = $claim->record->response_data['data'] ?? null;
        if (! is_array($data)) {
            throw new \RuntimeException('Contact replay response is unavailable.');
        }

        return [...$data, 'idempotent_replay' => true];
    }

    /** @param array<string, mixed> $result */
    private function completeContactMutation(
        ?V2IdempotencyClaim $claim,
        string $resourcePublicId,
        array $result
    ): void {
        if ($claim === null) {
            return;
        }
        $this->idempotency->complete(
            $claim->record,
            'contact_inquiry',
            $resourcePublicId,
            ['data' => $result]
        );
    }

    /** @return list<string> */
    private function contactEmailCorrelations(string $email): array
    {
        return $this->keyring->hashes(
            'v2_content_contact.contact_hmac_key',
            'v2_content_contact.contact_previous_hmac_keys',
            $email,
            'Contact correlation key'
        );
    }

    /** @return array{string, string, string} */
    private function type(string $type): array
    {
        if (! isset(self::TYPES[$type])) {
            throw $this->notFound();
        }

        return self::TYPES[$type];
    }

    private function contactHistory(
        int $contactId,
        ?string $from,
        string $to,
        Admin $admin,
        string $reason,
        string $requestId,
        mixed $now
    ): void {
        DB::table('contact_status_histories')->insert([
            'contact_inquiry_id' => $contactId,
            'from_status' => $from,
            'to_status' => $to,
            'actor_admin_id' => $admin->id,
            'reason_code' => $reason,
            'request_id' => $requestId,
            'occurred_at' => V2DatabaseTimestamp::format($now),
            'created_at' => V2DatabaseTimestamp::format($now),
            'updated_at' => V2DatabaseTimestamp::format($now),
        ]);
    }

    public function saveBannerImportRow(V2BannerImportExecution $execution): array
    {
        $execution = $execution->revalidate();
        $row = $execution->row;
        $category = DB::table('content_banner_categories')->where('id', $row->category_id)->first();
        if ($category === null) {
            throw $this->notFound('BANNER_CATEGORY_NOT_FOUND');
        }
        $parent = DB::table('content_banners')->where('external_id', $row->external_id)
            ->where('status', '<>', 'archived')->lockForUpdate()->first();
        $key = 'banner-import-save:'.$row->public_id;
        if ($parent === null) {
            if ($row->asset_public_id === null) {
                throw $this->conflict('BANNER_IMPORT_TARGET_CHANGED');
            }
            $created = $this->createAuthorizedBanner($execution, $execution->admin, [
                'external_id' => $row->external_id, 'category_id' => $category->public_id,
                'title' => $row->title, 'asset_id' => $row->asset_public_id,
                'show_on_top' => false, 'link_url' => null,
            ], $key);
            return ['id' => $created['id'], 'result' => 'created'];
        }
        $latest = DB::table('content_versions')->where('banner_id', $parent->id)
            ->orderByDesc('version_number')->lockForUpdate()->firstOrFail();
        $asset = DB::table('content_version_assets as link')->join('catalog_presentation_assets as asset', 'asset.id', '=', 'link.presentation_asset_id')
            ->where('link.content_version_id', $latest->id)->where('link.usage_type', 'image')
            ->first(['asset.public_id', 'asset.checksum_sha256']);
        if ($asset === null) {
            throw $this->invalid('BANNER_ASSET_REQUIRED');
        }
        $replace = $execution->job->refresh_existing_images && $row->fetch_image
            && $row->image_sha256 !== null && $asset->checksum_sha256 !== $row->image_sha256;
        if ($replace && $row->asset_public_id === null) {
            throw $this->conflict('BANNER_IMPORT_ASSET_STATE_INVALID');
        }
        $modelNumber = $row->model_number_provided ? $row->model_number : $parent->model_number;
        $versionChanged = $latest->title !== $row->title || (int) $latest->banner_category_id !== (int) $row->category_id || $replace;
        if (! $versionChanged && $modelNumber === $parent->model_number) {
            return ['id' => $parent->public_id, 'result' => 'unchanged'];
        }
        $claim = $this->claimBannerMutation($execution->admin, $key, [
            'action' => 'banner.import', 'row_id' => $row->public_id,
            'model_number' => $row->model_number, 'model_number_provided' => (bool) $row->model_number_provided,
            'external_id' => $row->external_id, 'title' => $row->title, 'category_id' => $category->public_id,
            'image_sha256' => $row->image_sha256,
        ]);
        if ($claim->replay) {
            return ['id' => $parent->public_id, 'result' => 'updated'];
        }
        $version = $versionChanged ? $this->createVersionRow('banner', 'banner_id', (int) $parent->id, (int) $latest->version_number + 1, [
            'title' => $row->title, 'category_id' => $category->public_id,
            'asset_id' => $replace ? $row->asset_public_id : $asset->public_id,
            'link_url' => $latest->link_url, 'show_on_top' => (bool) $latest->show_on_top,
            'sort_order' => (int) $latest->sort_order,
            'publish_start_at' => $latest->publish_start_at, 'publish_end_at' => $latest->publish_end_at,
        ], $execution->admin) : ['id' => $latest->public_id];
        DB::table('content_banners')->where('id', $parent->id)->update([
            'model_number' => $modelNumber, 'updated_at' => V2DatabaseTimestamp::format(now()),
        ]);
        $this->auditContent('content.banner_updated', $execution, 'banner', $parent->public_id, [
            'version_public_id' => $version['id'], 'import_id' => $execution->job->public_id,
            'model_number_before' => $parent->model_number, 'model_number_after' => $modelNumber,
            'row_id' => $row->public_id,
        ]);
        $result = ['id' => $parent->public_id, 'result' => 'updated'];
        $this->completeBannerMutation($claim, 'content_banner', $parent->public_id, $result);
        return $result;
    }

    /** @param array<string, mixed> $metadata */
    private function auditContent(
        string $action,
        V2AdminAuthorizationContext|V2BannerImportExecution $context,
        string $type,
        string $publicId,
        array $metadata = []
    ): void {
        $this->audit->record($action, [
            ...($context instanceof V2BannerImportExecution ? $context->auditAttributes() : [
                'request_id' => $context->requestId,
                'actor_type' => 'admin',
                'actor_public_id' => $context->adminPublicId,
                'actor_role' => $context->role->value,
                'auth_realm' => 'admin',
                'session_correlation_hash' => $context->sessionCorrelationHash,
            ]),
            'target_type' => str_replace('-', '_', $type),
            'target_public_id' => $publicId,
            'outcome' => 'success',
            'metadata' => $metadata,
            ...(array_key_exists('external_id_before', $metadata) ? [
                'before' => ['external_id' => $metadata['external_id_before']],
                'after' => ['external_id' => $metadata['external_id_after']],
            ] : []),
        ]);
    }

    /** @param array<string, mixed> $metadata */
    private function auditContact(
        string $action,
        V2AdminAuthorizationContext $context,
        Admin $admin,
        string $publicId,
        array $metadata = []
    ): void {
        $this->audit->record($action, [
            'request_id' => $context->requestId,
            'actor_type' => 'admin',
            'actor_public_id' => $admin->public_id,
            'actor_role' => $admin->role->value,
            'auth_realm' => 'admin',
            'session_correlation_hash' => $context->sessionCorrelationHash,
            'target_type' => 'contact_inquiry',
            'target_public_id' => $publicId,
            'outcome' => 'success',
            'metadata' => $metadata,
        ]);
    }

    private function identifier(mixed $value): string
    {
        if (
            ! is_string($value)
            || ! preg_match('/\A[a-z0-9]+(?:-[a-z0-9]+)*\z/', $value)
            || strlen($value) > 128
        ) {
            throw $this->invalid('CONTENT_IDENTIFIER_INVALID');
        }

        return $value;
    }

    /**
     * @param list<string> $allowed
     * @param list<string> $required
     * @param array<string, mixed> $input
     */
    private function assertFields(array $input, array $allowed, array $required): void
    {
        if (
            array_diff(array_keys($input), $allowed) !== []
            || array_diff($required, array_keys($input)) !== []
        ) {
            throw $this->invalid();
        }
    }

    private function uuid(mixed $value, string $code = 'CONTENT_REQUEST_INVALID'): string
    {
        if (! is_string($value) || ! Str::isUuid($value)) {
            throw $this->invalid($code);
        }

        return $value;
    }

    private function plainText(mixed $value, int $min, int $max): string
    {
        if (! is_string($value) || ! class_exists(Normalizer::class)) {
            throw $this->invalid();
        }
        $normalized = Normalizer::normalize(trim($value), Normalizer::FORM_C);
        if (
            ! is_string($normalized)
            || mb_strlen($normalized) < $min
            || mb_strlen($normalized) > $max
            || preg_match('/[<>]/u', $normalized) === 1
            || preg_match('/[\x00-\x08\x0B\x0C\x0E-\x1F\x7F]/u', $normalized) === 1
        ) {
            throw $this->invalid();
        }

        return $normalized;
    }

    private function string(mixed $value, int $min, int $max): string
    {
        if (! is_string($value)) {
            throw $this->invalid();
        }
        $value = trim($value);
        if (mb_strlen($value) < $min || mb_strlen($value) > $max) {
            throw $this->invalid();
        }

        return $value;
    }

    private function nullableString(mixed $value, int $max): ?string
    {
        return $value === null || $value === '' ? null : $this->string($value, 1, $max);
    }

    private function safeLink(mixed $value): ?string
    {
        if ($value === null || $value === '') {
            return null;
        }
        $link = $this->string($value, 1, 2048);
        if (
            str_starts_with($link, '/')
            && ! str_starts_with($link, '//')
            && ! str_contains($link, '\\')
            && preg_match('/[\x00-\x1F\x7F]/', $link) !== 1
        ) {
            return $link;
        }
        $parts = parse_url($link);
        if (
            filter_var($link, FILTER_VALIDATE_URL) === false
            || ! is_array($parts)
            || ! in_array(strtolower((string) ($parts['scheme'] ?? '')), ['http', 'https'], true)
            || ! isset($parts['host'])
            || isset($parts['user'])
            || isset($parts['pass'])
        ) {
            throw $this->invalid('CONTENT_LINK_INVALID');
        }

        return $link;
    }

    private function integer(mixed $value, int $min, int $max): int
    {
        if (! is_int($value) || $value < $min || $value > $max) {
            throw $this->invalid();
        }

        return $value;
    }

    private function date(mixed $value): CarbonImmutable
    {
        if (! is_string($value)) {
            throw $this->invalid('CONTENT_PUBLISH_PERIOD_INVALID');
        }
        try {
            return CarbonImmutable::parse($value)->startOfSecond();
        } catch (\Throwable) {
            throw $this->invalid('CONTENT_PUBLISH_PERIOD_INVALID');
        }
    }

    private function limit(int $limit): int
    {
        $max = (int) config('v2_content_contact.cursor_maximum', 100);
        if ($limit < 1 || $limit > $max) {
            throw $this->invalid('CONTENT_PAGE_SIZE_INVALID');
        }

        return $limit;
    }

    /** @param list<string> $allowed @return list<string>|null */
    private function statusFilter(?string $status, array $allowed): ?array
    {
        if ($status === null) {
            return null;
        }
        $statuses = array_values(array_unique(explode(',', $status)));
        if ($statuses === [] || array_diff($statuses, $allowed) !== []) {
            throw $this->invalid();
        }

        return $statuses;
    }

    private function invalid(string $code = 'CONTENT_REQUEST_INVALID'): V2ContentContactException
    {
        return new V2ContentContactException($code, 422, 'The Content request is invalid.');
    }

    private function conflict(string $code): V2ContentContactException
    {
        return new V2ContentContactException($code, 409, 'The Content operation conflicts.');
    }

    private function notFound(string $code = 'CONTENT_NOT_FOUND'): V2ContentContactException
    {
        return new V2ContentContactException($code, 404, 'The requested resource was not found.');
    }
}
