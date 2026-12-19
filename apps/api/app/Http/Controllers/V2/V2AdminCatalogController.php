<?php

namespace App\Http\Controllers\V2;

use App\Domain\Catalog\Exceptions\V2CatalogException;
use App\Domain\Catalog\Services\V2AdminCatalogReadService;
use App\Domain\Catalog\Services\V2CatalogMasterMutationService;
use App\Domain\Catalog\Services\V2GachaPurchaseCondition;
use App\Domain\Catalog\Services\V2GameCatalog;
use App\Domain\Identity\Enums\V2Permission;
use Illuminate\Support\Facades\DB;
use App\Domain\Identity\Contracts\V2AdminAuthorizationContext;
use App\Domain\Identity\Exceptions\V2AuthenticationException;
use App\Domain\Identity\Services\V2AdminFreshMfaAuthorizer;
use App\Http\Responses\V2ProblemDetails;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\Request;
use Illuminate\Http\Response;
use Illuminate\Support\Str;

final class V2AdminCatalogController
{
    public function __construct(
        private readonly V2AdminCatalogReadService $catalog,
        private readonly V2CatalogMasterMutationService $mutations,
        private readonly V2AdminFreshMfaAuthorizer $authorizer
    ) {
    }

    public function game(Request $request): JsonResponse
    {
        $op = Str::afterLast($request->route()->getName(), '.game');
        $ids = $request->route()->parameters();
        $input = $request->json()->all();
        $key = (string) $request->header('Idempotency-Key', '');
        $callback = function ($context) use ($op, $ids, $input, $key): array {
            $admin = $this->authorizer->authorizePermission($context, V2Permission::ManageCatalog);
            $games = app(V2GameCatalog::class);
            if (isset($ids['gacha_version_id'])) {
                return DB::transaction(function () use ($games, $context, $op, $ids, $input, $key): array {
                    $version = $games->version($ids);
                    $tier = $ids['tier_id'];
                    $id = $ids['gacha_version_id'];

                    return match ($op) {
                        'Prizes' => $games->prizes($version),
                        'Display' => $this->mutations->updatePrizeDisplay($context, $tier, $id, $ids['prize_id'], $key, $input),
                        'CorrectionPlan' => $this->mutations->previewPrizeDisplay($context, $tier, $id, $input),
                        'Correct' => $this->mutations->applyPrizeDisplay($context, $tier, $id, $key, $input),
                    };
                });
            }
            if (in_array($op, ['List', 'Lifecycle', 'Detail', 'Preflight', 'Preview'], true)) {
                return DB::transaction(fn () => $games->read($op, $ids, $input));
            }

            return $this->mutations->gameMutation($context, $admin, $op, $ids, $input, $key);
        };

        return in_array($op, ['List', 'Lifecycle', 'Detail', 'Preflight', 'Preview', 'Prizes', 'CorrectionPlan'], true)
            ? $this->handle($request, $callback) : $this->mutation($request, $callback);
    }

    public function categories(Request $request): JsonResponse
    {
        return $this->list($request, 'categories');
    }

    public function category(Request $request, string $catalogResourceId): JsonResponse
    {
        return $this->detail($request, 'category', $catalogResourceId);
    }

    public function createCategory(Request $request): JsonResponse
    {
        return $this->create($request, 'category');
    }

    public function updateCategory(Request $request, string $catalogResourceId): JsonResponse
    {
        return $this->update($request, 'category', $catalogResourceId);
    }

    public function archiveCategory(Request $request, string $catalogResourceId): JsonResponse
    {
        return $this->archive($request, 'category', $catalogResourceId);
    }

    public function tags(Request $request): JsonResponse
    {
        return $this->list($request, 'tags');
    }

    public function tag(Request $request, string $catalogResourceId): JsonResponse
    {
        return $this->detail($request, 'tag', $catalogResourceId);
    }

    public function createTag(Request $request): JsonResponse
    {
        return $this->create($request, 'tag');
    }

    public function updateTag(Request $request, string $catalogResourceId): JsonResponse
    {
        return $this->update($request, 'tag', $catalogResourceId);
    }

    public function archiveTag(Request $request, string $catalogResourceId): JsonResponse
    {
        return $this->archive($request, 'tag', $catalogResourceId);
    }

    public function ranks(Request $request): JsonResponse
    {
        return $this->list($request, 'ranks');
    }

    public function rank(Request $request, string $catalogResourceId): JsonResponse
    {
        return $this->detail($request, 'rank', $catalogResourceId);
    }

    public function createRank(Request $request): JsonResponse
    {
        return $this->create($request, 'rank');
    }

    public function updateRank(Request $request, string $catalogResourceId): JsonResponse
    {
        return $this->update($request, 'rank', $catalogResourceId);
    }

    public function reorderRanks(Request $request): JsonResponse
    {
        return $this->mutation(
            $request,
            fn (V2AdminAuthorizationContext $context): array =>
                $this->mutations->reorderRankMasters(
                    $context,
                    (string) $request->header('Idempotency-Key', ''),
                    $request->json()->all()
                )
        );
    }

    public function updatePrizeDisplay(Request $request, string $gachaId, string $versionId, string $prizeId): JsonResponse
    {
        return $this->mutation($request, fn (V2AdminAuthorizationContext $context): array =>
            $this->mutations->updatePrizeDisplay($context, $gachaId, $versionId, $prizeId, (string) $request->header('Idempotency-Key', ''), $request->json()->all()));
    }

    public function previewPrizeDisplay(Request $request, string $gachaId, string $versionId): JsonResponse
    {
        return $this->handle($request, fn (V2AdminAuthorizationContext $context): array =>
            $this->mutations->previewPrizeDisplay($context, $gachaId, $versionId, $request->json()->all()));
    }

    public function applyPrizeDisplay(Request $request, string $gachaId, string $versionId): JsonResponse
    {
        return $this->mutation($request, fn (V2AdminAuthorizationContext $context): array =>
            $this->mutations->applyPrizeDisplay($context, $gachaId, $versionId, (string) $request->header('Idempotency-Key', ''), $request->json()->all()));
    }

    public function previewPrizeImport(Request $request, string $gachaId, string $versionId): JsonResponse
    {
        return $this->handle($request, fn (V2AdminAuthorizationContext $context): array =>
            $this->mutations->previewPrizeImport($context, $gachaId, $versionId, $request->json()->all()));
    }

    public function applyPrizeImport(Request $request, string $gachaId, string $versionId): JsonResponse
    {
        return $this->mutation($request, fn (V2AdminAuthorizationContext $context): array =>
            $this->mutations->applyPrizeImport($context, $gachaId, $versionId, (string) $request->header('Idempotency-Key', ''), $request->json()->all()));
    }

    public function prizeImportHistory(Request $request, string $gachaId, string $versionId): JsonResponse
    {
        return $this->handle($request, fn (V2AdminAuthorizationContext $context): array =>
            $this->mutations->prizeImportHistory($context, $gachaId, $versionId, $request->query('before')));
    }

    public function prizes(Request $request): JsonResponse
    {
        return $this->list($request, 'prizes');
    }

    public function prize(Request $request, string $catalogResourceId): JsonResponse
    {
        return $this->detail($request, 'prize', $catalogResourceId);
    }

    public function createPrize(Request $request): JsonResponse
    {
        return $this->create($request, 'prize');
    }

    public function updatePrize(Request $request, string $catalogResourceId): JsonResponse
    {
        return $this->update($request, 'prize', $catalogResourceId);
    }

    public function archivePrize(Request $request, string $catalogResourceId): JsonResponse
    {
        return $this->archive($request, 'prize', $catalogResourceId);
    }

    public function assets(Request $request): JsonResponse
    {
        return $this->list($request, 'assets');
    }

    public function asset(Request $request, string $catalogResourceId): JsonResponse
    {
        return $this->detail($request, 'asset', $catalogResourceId);
    }

    public function createAsset(Request $request): JsonResponse
    {
        return $this->create($request, 'asset');
    }

    public function updateAsset(Request $request, string $catalogResourceId): JsonResponse
    {
        return $this->update($request, 'asset', $catalogResourceId);
    }

    public function archiveAsset(Request $request, string $catalogResourceId): JsonResponse
    {
        return $this->archive($request, 'asset', $catalogResourceId);
    }

    public function rankEffects(Request $request): JsonResponse
    {
        return $this->list($request, 'rankEffects');
    }

    public function rankEffect(Request $request, string $catalogResourceId): JsonResponse
    {
        return $this->detail($request, 'rankEffect', $catalogResourceId);
    }

    public function createRankEffect(Request $request): JsonResponse
    {
        return $this->mutation(
            $request,
            fn (V2AdminAuthorizationContext $context): array =>
                $this->mutations->createRankEffect(
                    $context,
                    (string) $request->header('Idempotency-Key', ''),
                    $this->rankEffectInput($request)
                )
        );
    }

    public function updateRankEffect(
        Request $request,
        string $catalogResourceId
    ): JsonResponse {
        return $this->mutation(
            $request,
            fn (V2AdminAuthorizationContext $context): array =>
                $this->mutations->updateRankEffect(
                    $context,
                    $catalogResourceId,
                    (string) $request->header('Idempotency-Key', ''),
                    $this->rankEffectInput($request)
                )
        );
    }

    private function rankEffectInput(Request $request): array
    {
        $input = $request->json()->all();
        if ($request->query->has('media_type') && (
            $request->query('media_type') !== 'video' || ($input['asset_type'] ?? null) !== 'video'
        )) {
            throw new V2CatalogException('CATALOG_MUTATION_INVALID', 422, 'Rank Video registration requires a video.');
        }

        return $input;
    }

    public function gachas(Request $request): JsonResponse
    {
        return $this->list($request, 'gachas');
    }

    public function gacha(Request $request, string $gachaId): JsonResponse
    {
        return $this->detail($request, 'gacha', $gachaId);
    }

    public function gachaUsageHistory(Request $request, string $gachaId): JsonResponse
    {
        return $this->handle(
            $request,
            fn (V2AdminAuthorizationContext $context): array =>
                $this->catalog->gachaUsageHistory($context, $gachaId, $request->query())
        );
    }

    public function gachaUsageHistoryDetail(
        Request $request,
        string $gachaId,
        string $drawRequestId
    ): JsonResponse {
        return $this->handle(
            $request,
            fn (V2AdminAuthorizationContext $context): array =>
                $this->catalog->gachaUsageHistoryDetail(
                    $context,
                    $gachaId,
                    $drawRequestId
                )
        );
    }

    public function createGacha(Request $request): JsonResponse
    {
        return $this->mutation(
            $request,
            fn (V2AdminAuthorizationContext $context): array =>
                $this->mutations->createGacha(
                    $context,
                    (string) $request->header('Idempotency-Key', ''),
                    $request->json()->all()
                )
        );
    }

    public function createComposition(Request $request): JsonResponse
    {
        return $this->mutation($request, fn (V2AdminAuthorizationContext $context): array =>
            $this->mutations->saveComposition($context, (string) $request->header('Idempotency-Key', ''), $request->json()->all()));
    }

    public function updateComposition(Request $request, string $gachaId): JsonResponse
    {
        return $this->mutation($request, fn (V2AdminAuthorizationContext $context): array =>
            $this->mutations->saveComposition($context, (string) $request->header('Idempotency-Key', ''), $request->json()->all(), $gachaId));
    }

    public function composition(Request $request, string $gachaId): JsonResponse
    {
        return $this->handle($request, fn (V2AdminAuthorizationContext $context): array => $this->catalog->composition($context, $gachaId));
    }

    public function copyGacha(Request $request, string $gachaId): JsonResponse
    {
        return $this->handle($request, fn (V2AdminAuthorizationContext $context): array => $this->catalog->composition($context, $gachaId, true));
    }

    public function updateLoginInventory(Request $request, string $gachaId, string $prizeId): JsonResponse
    {
        return $this->mutation($request, fn (V2AdminAuthorizationContext $context): array =>
            $this->mutations->updateLoginInventory($context, $gachaId, $prizeId, (string) $request->header('Idempotency-Key', ''), $request->json()->all()));
    }

    public function createGachaCore(Request $request): JsonResponse
    {
        return $this->mutation(
            $request,
            fn (V2AdminAuthorizationContext $context): array =>
                $this->mutations->createGachaCore(
                    $context,
                    (string) $request->header('Idempotency-Key', ''),
                    $request->json()->all()
                )
        );
    }

    public function uploadGachaThumbnail(Request $request): JsonResponse
    {
        return $this->mutation(
            $request,
            fn (V2AdminAuthorizationContext $context): array =>
                $this->mutations->uploadGachaThumbnail(
                    $context,
                    (string) $request->header('Idempotency-Key', ''),
                    $request->json()->all()
                )
        );
    }

    public function presentationAssetContent(
        Request $request,
        string $catalogResourceId
    ): Response|JsonResponse {
        try {
            $context = $this->authorizer->context($request, $this->requestId($request));
            $asset = $this->catalog->presentationAssetContent($context, $catalogResourceId);

            return response($asset['content'], 200, [
                'Content-Type' => $asset['mime_type'],
                'Cache-Control' => 'private, no-store',
                'X-Content-Type-Options' => 'nosniff',
                'X-Request-Id' => $context->requestId,
                'X-Oripa-Api-Version' => '2',
            ]);
        } catch (V2AuthenticationException $exception) {
            return V2ProblemDetails::fromAuthentication($request, $exception);
        } catch (V2CatalogException $exception) {
            $requestId = $this->requestId($request);

            return response()->json([
                'type' => 'https://oripa.example/problems/'
                    .strtolower($exception->errorCode),
                'title' => $exception->getMessage(),
                'status' => $exception->status,
                'code' => $exception->errorCode,
                'request_id' => $requestId,
                'retryable' => false,
                ...$exception->details,
            ], $exception->status, [
                'Content-Type' => 'application/problem+json',
                'Cache-Control' => 'private, no-store',
                'X-Request-Id' => $requestId,
                'X-Oripa-Api-Version' => '2',
            ]);
        }
    }

    public function updateGacha(Request $request, string $gachaId): JsonResponse
    {
        return $this->mutation(
            $request,
            fn (V2AdminAuthorizationContext $context): array =>
                $this->mutations->updateGacha(
                    $context,
                    $gachaId,
                    (string) $request->header('Idempotency-Key', ''),
                    $request->json()->all()
                )
        );
    }

    public function archiveGacha(Request $request, string $gachaId): JsonResponse
    {
        return $this->mutation(
            $request,
            fn (V2AdminAuthorizationContext $context): array =>
                $this->mutations->archiveGacha(
                    $context,
                    $gachaId,
                    (string) $request->header('Idempotency-Key', ''),
                    $request->json()->all()
                )
        );
    }

    public function gachaVersions(Request $request, string $gachaId): JsonResponse
    {
        return $this->handle(
            $request,
            fn (V2AdminAuthorizationContext $context): array =>
                $this->catalog->gachaVersions($context, $gachaId, $request->query())
        );
    }

    public function gachaVersion(
        Request $request,
        string $gachaId,
        string $versionId
    ): JsonResponse {
        return $this->handle(
            $request,
            fn (V2AdminAuthorizationContext $context): array =>
                $this->catalog->gachaVersion($context, $gachaId, $versionId)
        );
    }

    public function gachaVersionRanks(
        Request $request,
        string $gachaId,
        string $versionId
    ): JsonResponse {
        return $this->handle(
            $request,
            fn (V2AdminAuthorizationContext $context): array =>
                $this->catalog->gachaVersionRanks($context, $gachaId, $versionId)
        );
    }

    public function gachaRanks(Request $request, string $gachaId): JsonResponse
    {
        return $this->handle(
            $request,
            fn (V2AdminAuthorizationContext $context): array =>
                $this->catalog->gachaRanks($context, $gachaId)
        );
    }

    public function setGachaRankVideo(
        Request $request,
        string $gachaId,
        string $rankId
    ): JsonResponse {
        return $this->mutation(
            $request,
            fn (V2AdminAuthorizationContext $context): array =>
                $this->mutations->setGachaRankVideo(
                    $context,
                    $gachaId,
                    $rankId,
                    (string) $request->header('Idempotency-Key', ''),
                    $request->json()->all()
                )
        );
    }

    public function setGachaRankVideos(Request $request, string $gachaId, string $rankId): JsonResponse
    {
        return $this->mutation(
            $request,
            fn (V2AdminAuthorizationContext $context): array => $this->mutations->setGachaRankVideos(
                $context, $gachaId, $rankId, (string) $request->header('Idempotency-Key', ''), $request->json()->all()
            )
        );
    }

    public function unsetGachaRankVideo(
        Request $request,
        string $gachaId,
        string $rankId
    ): JsonResponse {
        return $this->mutation(
            $request,
            fn (V2AdminAuthorizationContext $context): array =>
                $this->mutations->unsetGachaRankVideo(
                    $context,
                    $gachaId,
                    $rankId,
                    (string) $request->header('Idempotency-Key', ''),
                    $request->json()->all()
                )
        );
    }

    public function createGachaVersionRank(
        Request $request,
        string $gachaId,
        string $versionId
    ): JsonResponse {
        return $this->mutation(
            $request,
            fn (V2AdminAuthorizationContext $context): array =>
                $this->mutations->createGachaDraftRank(
                    $context,
                    $gachaId,
                    $versionId,
                    (string) $request->header('Idempotency-Key', ''),
                    $request->json()->all()
                )
        );
    }

    public function updateGachaVersionRank(
        Request $request,
        string $gachaId,
        string $versionId,
        string $rankId
    ): JsonResponse {
        return $this->mutation(
            $request,
            fn (V2AdminAuthorizationContext $context): array =>
                $this->mutations->updateGachaDraftRank(
                    $context,
                    $gachaId,
                    $versionId,
                    $rankId,
                    (string) $request->header('Idempotency-Key', ''),
                    $request->json()->all()
                )
        );
    }

    public function gachaVersionPrizes(
        Request $request,
        string $gachaId,
        string $versionId
    ): JsonResponse {
        return $this->handle(
            $request,
            fn (V2AdminAuthorizationContext $context): array =>
                $this->catalog->gachaVersionPrizes($context, $gachaId, $versionId)
        );
    }

    public function createGachaVersionPrize(
        Request $request,
        string $gachaId,
        string $versionId
    ): JsonResponse {
        return $this->mutation(
            $request,
            fn (V2AdminAuthorizationContext $context): array =>
                $this->mutations->createGachaDraftPrize(
                    $context,
                    $gachaId,
                    $versionId,
                    (string) $request->header('Idempotency-Key', ''),
                    $request->json()->all()
                )
        );
    }

    public function removeGachaDraftPrize(
        Request $request,
        string $gachaId,
        string $versionId,
        string $prizeId
    ): JsonResponse {
        return $this->mutation(
            $request,
            fn (V2AdminAuthorizationContext $context): array =>
                $this->mutations->removeGachaDraftPrize(
                    $context, $gachaId, $versionId, $prizeId,
                    (string) $request->header('Idempotency-Key', ''),
                    $request->json()->all()
                )
        );
    }

    public function createGachaRankPrize(
        Request $request,
        string $gachaId,
        string $versionId,
        string $rankId
    ): JsonResponse {
        return $this->mutation(
            $request,
            fn (V2AdminAuthorizationContext $context): array =>
                $this->mutations->createGachaRankPrize(
                    $context,
                    $gachaId,
                    $versionId,
                    $rankId,
                    (string) $request->header('Idempotency-Key', ''),
                    $request->json()->all()
                )
        );
    }

    public function updateGachaVersionPrize(
        Request $request,
        string $gachaId,
        string $versionId,
        string $prizeId
    ): JsonResponse {
        return $this->mutation(
            $request,
            fn (V2AdminAuthorizationContext $context): array =>
                $this->mutations->updateGachaDraftPrize(
                    $context,
                    $gachaId,
                    $versionId,
                    $prizeId,
                    (string) $request->header('Idempotency-Key', ''),
                    $request->json()->all()
                )
        );
    }

    public function updateGachaRankPrize(
        Request $request,
        string $gachaId,
        string $versionId,
        string $rankId,
        string $prizeId
    ): JsonResponse {
        return $this->mutation(
            $request,
            fn (V2AdminAuthorizationContext $context): array =>
                $this->mutations->updateGachaRankPrize(
                    $context,
                    $gachaId,
                    $versionId,
                    $rankId,
                    $prizeId,
                    (string) $request->header('Idempotency-Key', ''),
                    $request->json()->all()
                )
        );
    }

    public function createGachaDraft(Request $request, string $gachaId): JsonResponse
    {
        return $this->mutation(
            $request,
            fn (V2AdminAuthorizationContext $context): array =>
                $this->mutations->createGachaDraft(
                    $context,
                    $gachaId,
                    (string) $request->header('Idempotency-Key', ''),
                    $request->json()->all()
                )
        );
    }

    public function cloneGachaDraft(
        Request $request,
        string $gachaId,
        string $versionId
    ): JsonResponse {
        return $this->mutation(
            $request,
            fn (V2AdminAuthorizationContext $context): array =>
                $this->mutations->cloneGachaDraft(
                    $context,
                    $gachaId,
                    $versionId,
                    (string) $request->header('Idempotency-Key', ''),
                    $request->json()->all()
                )
        );
    }

    public function updateGachaDraft(
        Request $request,
        string $gachaId,
        string $versionId
    ): JsonResponse {
        return $this->mutation(
            $request,
            fn (V2AdminAuthorizationContext $context): array =>
                $this->mutations->updateGachaDraft(
                    $context,
                    $gachaId,
                    $versionId,
                    (string) $request->header('Idempotency-Key', ''),
                    $request->json()->all()
                )
        );
    }

    public function archiveGachaDraft(
        Request $request,
        string $gachaId,
        string $versionId
    ): JsonResponse {
        return $this->mutation(
            $request,
            fn (V2AdminAuthorizationContext $context): array =>
                $this->mutations->archiveGachaDraft(
                    $context,
                    $gachaId,
                    $versionId,
                    (string) $request->header('Idempotency-Key', ''),
                    $request->json()->all()
                )
        );
    }

    public function probabilityVersions(
        Request $request,
        string $gachaId,
        string $versionId
    ): JsonResponse {
        return $this->handle(
            $request,
            fn (V2AdminAuthorizationContext $context): array =>
                $this->catalog->probabilityVersions(
                    $context,
                    $gachaId,
                    $versionId,
                    $request->query()
                )
        );
    }

    public function probabilityVersion(
        Request $request,
        string $gachaId,
        string $versionId,
        string $probabilityVersionId
    ): JsonResponse {
        return $this->handle(
            $request,
            fn (V2AdminAuthorizationContext $context): array =>
                $this->catalog->probabilityVersion(
                    $context,
                    $gachaId,
                    $versionId,
                    $probabilityVersionId
                )
        );
    }

    public function publishedProbabilityCandidates(
        Request $request,
        string $gachaId,
        string $versionId
    ): JsonResponse {
        return $this->handle(
            $request,
            fn (V2AdminAuthorizationContext $context): array =>
                $this->catalog->publishedProbabilityCandidates(
                    $context,
                    $gachaId,
                    $versionId,
                    $request->query()
                )
        );
    }

    public function gachaProbabilitySelection(
        Request $request,
        string $gachaId,
        string $versionId
    ): JsonResponse {
        return $this->handle(
            $request,
            fn (V2AdminAuthorizationContext $context): array =>
                $this->catalog->gachaProbabilitySelection(
                    $context,
                    $gachaId,
                    $versionId
                )
        );
    }

    public function selectGachaProbability(
        Request $request,
        string $gachaId,
        string $versionId
    ): JsonResponse {
        return $this->mutation(
            $request,
            fn (V2AdminAuthorizationContext $context): array =>
                $this->mutations->selectPublishedProbability(
                    $context,
                    $gachaId,
                    $versionId,
                    (string) $request->header('Idempotency-Key', ''),
                    $request->json()->all()
                )
        );
    }

    public function preflightGachaPublish(
        Request $request,
        string $gachaId,
        string $versionId
    ): JsonResponse {
        return $this->mutation(
            $request,
            fn (V2AdminAuthorizationContext $context): array =>
                $this->mutations->preflightGachaPublish(
                    $context,
                    $gachaId,
                    $versionId,
                    (string) $request->header('Idempotency-Key', ''),
                    $request->json()->all()
                )
        );
    }

    public function gachaPublishState(
        Request $request,
        string $gachaId
    ): JsonResponse {
        return $this->handle(
            $request,
            fn (V2AdminAuthorizationContext $context): array =>
                $this->catalog->gachaPublishState($context, $gachaId)
        );
    }

    public function gachaSalesState(
        Request $request,
        string $gachaId
    ): JsonResponse {
        return $this->handle(
            $request,
            fn (V2AdminAuthorizationContext $context): array =>
                $this->catalog->gachaSalesState($context, $gachaId)
        );
    }

    public function preflightGachaSalesPause(
        Request $request,
        string $gachaId
    ): JsonResponse {
        return $this->mutation(
            $request,
            fn (V2AdminAuthorizationContext $context): array =>
                $this->mutations->preflightGachaSalesPause(
                    $context,
                    $gachaId,
                    (string) $request->header('Idempotency-Key', ''),
                    $request->json()->all()
                )
        );
    }

    public function pauseGachaSales(
        Request $request,
        string $gachaId
    ): JsonResponse {
        return $this->mutation(
            $request,
            fn (V2AdminAuthorizationContext $context): array =>
                $this->mutations->pauseGachaSales(
                    $context,
                    $gachaId,
                    (string) $request->header('Idempotency-Key', ''),
                    $request->json()->all()
                )
        );
    }

    public function preflightGachaSalesResume(
        Request $request,
        string $gachaId
    ): JsonResponse {
        return $this->mutation(
            $request,
            fn (V2AdminAuthorizationContext $context): array =>
                $this->mutations->preflightGachaSalesResume(
                    $context,
                    $gachaId,
                    (string) $request->header('Idempotency-Key', ''),
                    $request->json()->all()
                )
        );
    }

    public function resumeGachaSales(
        Request $request,
        string $gachaId
    ): JsonResponse {
        return $this->mutation(
            $request,
            fn (V2AdminAuthorizationContext $context): array =>
                $this->mutations->resumeGachaSales(
                    $context,
                    $gachaId,
                    (string) $request->header('Idempotency-Key', ''),
                    $request->json()->all()
                )
        );
    }

    public function gachaUnpublishState(
        Request $request,
        string $gachaId
    ): JsonResponse {
        return $this->handle(
            $request,
            fn (V2AdminAuthorizationContext $context): array =>
                $this->catalog->gachaUnpublishState($context, $gachaId)
        );
    }

    public function preflightGachaUnpublish(
        Request $request,
        string $gachaId
    ): JsonResponse {
        return $this->mutation(
            $request,
            fn (V2AdminAuthorizationContext $context): array =>
                $this->mutations->preflightGachaUnpublish(
                    $context,
                    $gachaId,
                    (string) $request->header('Idempotency-Key', ''),
                    $request->json()->all()
                )
        );
    }

    public function unpublishGacha(
        Request $request,
        string $gachaId
    ): JsonResponse {
        return $this->mutation(
            $request,
            fn (V2AdminAuthorizationContext $context): array =>
                $this->mutations->unpublishGacha(
                    $context,
                    $gachaId,
                    (string) $request->header('Idempotency-Key', ''),
                    $request->json()->all()
                )
        );
    }

    public function publishGachaVersionImmediately(
        Request $request,
        string $gachaId,
        string $versionId
    ): JsonResponse {
        return $this->mutation(
            $request,
            fn (V2AdminAuthorizationContext $context): array =>
                $this->mutations->publishGachaVersionImmediately(
                    $context,
                    $gachaId,
                    $versionId,
                    (string) $request->header('Idempotency-Key', ''),
                    $request->json()->all()
                )
        );
    }

    public function gachaPublishSchedule(
        Request $request,
        string $gachaId,
        string $versionId
    ): JsonResponse {
        return $this->handle(
            $request,
            fn (V2AdminAuthorizationContext $context): array =>
                $this->catalog->gachaPublishSchedule(
                    $context,
                    $gachaId,
                    $versionId
                )
        );
    }

    public function preflightGachaPublishSchedule(
        Request $request,
        string $gachaId,
        string $versionId
    ): JsonResponse {
        return $this->mutation(
            $request,
            fn (V2AdminAuthorizationContext $context): array =>
                $this->mutations->preflightGachaPublishSchedule(
                    $context,
                    $gachaId,
                    $versionId,
                    (string) $request->header('Idempotency-Key', ''),
                    $request->json()->all()
                )
        );
    }

    public function scheduleGachaVersionPublish(
        Request $request,
        string $gachaId,
        string $versionId
    ): JsonResponse {
        return $this->mutation(
            $request,
            fn (V2AdminAuthorizationContext $context): array =>
                $this->mutations->scheduleGachaVersionPublish(
                    $context,
                    $gachaId,
                    $versionId,
                    (string) $request->header('Idempotency-Key', ''),
                    $request->json()->all()
                )
        );
    }

    public function cancelGachaVersionPublishSchedule(
        Request $request,
        string $gachaId,
        string $versionId,
        string $scheduleId
    ): JsonResponse {
        return $this->mutation(
            $request,
            fn (V2AdminAuthorizationContext $context): array =>
                $this->mutations->cancelGachaVersionPublishSchedule(
                    $context,
                    $gachaId,
                    $versionId,
                    $scheduleId,
                    (string) $request->header('Idempotency-Key', ''),
                    $request->json()->all()
                )
        );
    }

    public function createProbabilityDraft(
        Request $request,
        string $gachaId,
        string $versionId
    ): JsonResponse {
        return $this->mutation(
            $request,
            fn (V2AdminAuthorizationContext $context): array =>
                $this->mutations->createProbabilityDraft(
                    $context,
                    $gachaId,
                    $versionId,
                    (string) $request->header('Idempotency-Key', ''),
                    $request->json()->all()
                )
        );
    }

    public function cloneProbabilityDraft(
        Request $request,
        string $gachaId,
        string $versionId,
        string $probabilityVersionId
    ): JsonResponse {
        return $this->mutation(
            $request,
            fn (V2AdminAuthorizationContext $context): array =>
                $this->mutations->cloneProbabilityDraft(
                    $context,
                    $gachaId,
                    $versionId,
                    $probabilityVersionId,
                    (string) $request->header('Idempotency-Key', ''),
                    $request->json()->all()
                )
        );
    }

    public function replaceProbabilityEntries(
        Request $request,
        string $gachaId,
        string $versionId,
        string $probabilityVersionId
    ): JsonResponse {
        return $this->mutation(
            $request,
            fn (V2AdminAuthorizationContext $context): array =>
                $this->mutations->replaceProbabilityEntries(
                    $context,
                    $gachaId,
                    $versionId,
                    $probabilityVersionId,
                    (string) $request->header('Idempotency-Key', ''),
                    $request->json()->all()
                )
        );
    }

    public function validateProbabilityDraft(
        Request $request,
        string $gachaId,
        string $versionId,
        string $probabilityVersionId
    ): JsonResponse {
        return $this->mutation(
            $request,
            fn (V2AdminAuthorizationContext $context): array =>
                $this->mutations->validateProbabilityDraft(
                    $context,
                    $gachaId,
                    $versionId,
                    $probabilityVersionId,
                    (string) $request->header('Idempotency-Key', ''),
                    $request->json()->all()
                )
        );
    }

    public function archiveProbabilityDraft(
        Request $request,
        string $gachaId,
        string $versionId,
        string $probabilityVersionId
    ): JsonResponse {
        return $this->mutation(
            $request,
            fn (V2AdminAuthorizationContext $context): array =>
                $this->mutations->archiveProbabilityDraft(
                    $context,
                    $gachaId,
                    $versionId,
                    $probabilityVersionId,
                    (string) $request->header('Idempotency-Key', ''),
                    $request->json()->all()
                )
        );
    }

    public function preflightProbabilityPublish(
        Request $request,
        string $gachaId,
        string $versionId,
        string $probabilityVersionId
    ): JsonResponse {
        return $this->mutation(
            $request,
            fn (V2AdminAuthorizationContext $context): array =>
                $this->mutations->preflightProbabilityPublish(
                    $context,
                    $gachaId,
                    $versionId,
                    $probabilityVersionId,
                    (string) $request->header('Idempotency-Key', ''),
                    $request->json()->all()
                )
        );
    }

    public function publishProbabilityDraft(
        Request $request,
        string $gachaId,
        string $versionId,
        string $probabilityVersionId
    ): JsonResponse {
        return $this->mutation(
            $request,
            fn (V2AdminAuthorizationContext $context): array =>
                $this->mutations->publishProbabilityDraft(
                    $context,
                    $gachaId,
                    $versionId,
                    $probabilityVersionId,
                    (string) $request->header('Idempotency-Key', ''),
                    $request->json()->all()
                )
        );
    }

    private function list(Request $request, string $method): JsonResponse
    {
        return $this->handle(
            $request,
            fn (V2AdminAuthorizationContext $context): array =>
                $this->catalog->{$method}($context, $request->query())
        );
    }

    private function detail(
        Request $request,
        string $method,
        string $publicId
    ): JsonResponse {
        return $this->handle(
            $request,
            fn (V2AdminAuthorizationContext $context): array =>
                $this->catalog->{$method}($context, $publicId)
        );
    }

    private function create(Request $request, string $resource): JsonResponse
    {
        return $this->mutation(
            $request,
            fn (V2AdminAuthorizationContext $context): array =>
                $this->mutations->create(
                    $context,
                    $resource,
                    (string) $request->header('Idempotency-Key', ''),
                    $request->json()->all()
                )
        );
    }

    private function update(
        Request $request,
        string $resource,
        string $publicId
    ): JsonResponse {
        return $this->mutation(
            $request,
            fn (V2AdminAuthorizationContext $context): array =>
                $this->mutations->update(
                    $context,
                    $resource,
                    $publicId,
                    (string) $request->header('Idempotency-Key', ''),
                    $request->json()->all()
                )
        );
    }

    private function archive(
        Request $request,
        string $resource,
        string $publicId
    ): JsonResponse {
        return $this->mutation(
            $request,
            fn (V2AdminAuthorizationContext $context): array =>
                $this->mutations->archive(
                    $context,
                    $resource,
                    $publicId,
                    (string) $request->header('Idempotency-Key', ''),
                    $request->json()->all()
                )
        );
    }

    /**
     * @param callable(V2AdminAuthorizationContext): array<string, mixed> $callback
     */
    private function handle(Request $request, callable $callback): JsonResponse
    {
        try {
            $context = $this->authorizer->context($request, $this->requestId($request));
            if (V2GameCatalog::isTier($request->route('gachaId'))) {
                throw new V2CatalogException('CATALOG_RESOURCE_NOT_FOUND', 404, 'Use game management.');
            }

            return response()->json($callback($context), 200, [
                'Cache-Control' => 'private, no-store',
                'X-Request-Id' => $context->requestId,
                'X-Oripa-Api-Version' => '2',
            ]);
        } catch (V2AuthenticationException $exception) {
            return V2ProblemDetails::fromAuthentication($request, $exception);
        } catch (V2CatalogException $exception) {
            $requestId = $this->requestId($request);

            return response()->json([
                'type' => 'https://oripa.example/problems/'
                    .strtolower($exception->errorCode),
                'title' => $exception->getMessage(),
                'status' => $exception->status,
                'code' => $exception->errorCode,
                'request_id' => $requestId,
                'retryable' => false,
                ...$exception->details,
            ], $exception->status, [
                'Content-Type' => 'application/problem+json',
                'Cache-Control' => 'private, no-store',
                'X-Request-Id' => $requestId,
                'X-Oripa-Api-Version' => '2',
            ]);
        }
    }

    private function purchaseErrors(V2CatalogException $exception): array
    {
        $errors = $exception->details['errors'] ?? null;
        if (! is_array($errors)) {
            return [];
        }
        $allowed = match ([$exception->status, $exception->errorCode]) {
            [422, 'CATALOG_MUTATION_INVALID'] => [
                'purchase_count_mode' => ['COUNT_MODE_INVALID', 'COUNT_ZERO_WITH_RIGHTS', 'COUNT_LT_ONE_WITH_RIGHTS', 'ZERO_COUNT_POSITIVE_AMOUNT'],
                'purchase_amount_mode' => ['AMOUNT_MODE_INVALID', 'AMOUNT_WITH_RIGHTS', 'ZERO_AMOUNT_POSITIVE_COUNT'],
                'purchase_count_value' => ['COUNT_REQUIRED', 'COUNT_INVALID'],
                'purchase_amount_value' => ['AMOUNT_REQUIRED', 'AMOUNT_INVALID'],
                'purchase_right_unit_amount' => ['UNIT_INVALID', 'UNIT_TOO_LARGE', 'UNIT_REQUIRED_FOR_CAP'],
                'purchase_right_max_count' => ['CAP_INVALID'],
                'allowed_draw_counts' => ['SINGLE_DRAW_REQUIRED'],
                'gacha_type' => ['STANDARD_ONLY'],
            ],
            [409, 'CATALOG_GACHA_POST_PUBLISH_FIELD_IMMUTABLE'] => [
                ...array_fill_keys(V2GachaPurchaseCondition::FIELDS, ['PURCHASE_CONDITIONS_LOCKED']),
                'publish_end_at' => ['END_TIME_LOCKED'],
                'total_inventory' => ['RESTOCK_CLOSED'],
                'available_inventory' => ['RESTOCK_CLOSED'],
            ],
            default => [],
        };
        $safe = [];
        foreach ($allowed as $field => $reasons) {
            $values = $errors[$field] ?? null;
            if (is_array($values) && array_is_list($values)) {
                foreach ($reasons as $reason) {
                    if (in_array($reason, $values, true)) {
                        $safe[$field][] = $reason;
                    }
                }
            }
        }

        return $safe === [] ? [] : ['errors' => $safe];
    }

    /**
     * @param callable(V2AdminAuthorizationContext): array{
     *   data: array<string, mixed>,
     *   idempotent_replay: bool,
     *   status: int
     * } $callback
     */
    private function mutation(Request $request, callable $callback): JsonResponse
    {
        try {
            $context = $this->authorizer->context($request, $this->requestId($request));
            if (V2GameCatalog::isTier($request->route('gachaId'))) {
                throw new V2CatalogException('CATALOG_RESOURCE_NOT_FOUND', 404, 'Use game management.');
            }
            $result = $callback($context);
            $status = $result['status'];
            unset($result['status']);

            return response()->json($result, $status, [
                'Cache-Control' => 'private, no-store',
                'X-Request-Id' => $context->requestId,
                'X-Oripa-Api-Version' => '2',
                'Idempotency-Replayed' => $result['idempotent_replay'] ? 'true' : 'false',
            ]);
        } catch (V2AuthenticationException $exception) {
            return V2ProblemDetails::fromAuthentication($request, $exception);
        } catch (V2CatalogException $exception) {
            $requestId = $this->requestId($request);

            return response()->json([
                'type' => 'https://oripa.example/problems/'
                    .strtolower($exception->errorCode),
                'title' => $exception->getMessage(),
                'status' => $exception->status,
                'code' => $exception->errorCode,
                'request_id' => $requestId,
                'retryable' => false,
                ...array_intersect_key($exception->details, ['error_csv_base64' => true, 'error_count' => true]),
                ...$this->purchaseErrors($exception),
            ], $exception->status, [
                'Content-Type' => 'application/problem+json',
                'Cache-Control' => 'private, no-store',
                'X-Request-Id' => $requestId,
                'X-Oripa-Api-Version' => '2',
            ]);
        }
    }

    private function requestId(Request $request): string
    {
        $stored = $request->attributes->get('v2_request_id');
        if (is_string($stored) && Str::isUuid($stored)) {
            return $stored;
        }
        $header = $request->header('X-Request-Id');
        $requestId = is_string($header) && Str::isUuid($header)
            ? $header
            : (string) Str::uuid7();
        $request->attributes->set('v2_request_id', $requestId);
        $request->headers->set('X-Request-Id', $requestId);

        return $requestId;
    }
}
