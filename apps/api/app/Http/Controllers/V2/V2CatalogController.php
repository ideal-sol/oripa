<?php

namespace App\Http\Controllers\V2;

use App\Domain\Catalog\Exceptions\V2CatalogException;
use App\Domain\Catalog\Services\V2CatalogReadService;
use App\Domain\Catalog\Services\V2LoginCatalogReadService;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\Request;
use Illuminate\Http\Response;
use Illuminate\Support\Facades\Auth;
use Illuminate\Support\Str;

final class V2CatalogController
{
    // Current presentation can change without a new version. Revalidate both detail URLs before reuse.
    private const DETAIL_CACHE_CONTROL = 'public, max-age=60, no-cache';

    public function __construct(
        private readonly V2CatalogReadService $catalog
    ) {
    }

    public function games(Request $request, ?string $id = null): JsonResponse
    {
        $read = app(\App\Domain\Catalog\Services\V2GameRead::class);
        $operation = $request->route()->getName();
        try {
            $data = match ($operation) {
                'v2.public.games.index' => $read->listing($request->query()),
                'v2.public.games.history' => $read->history(Auth::guard('v2_user')->user()?->id
                    ?? throw new V2CatalogException('LOGIN_REQUIRED', 401, 'ログインしてください。'), $request->query()),
                'v2.public.games.lineup' => $read->published($id, $request->query()),
                'v2.public.games.detail' => $request->query() === [] ? $read->published($id, null)
                    : throw new V2CatalogException('INVALID_GAME_INPUT', 422, '取得条件を確認してください。'),
            };

            return $this->success($data, $request, 'private, no-store');
        } catch (V2CatalogException $exception) {
            return $this->problem($request, $exception);
        }
    }

    public function loginGachas(Request $request): JsonResponse
    {
        $response = $this->success(app(V2LoginCatalogReadService::class)->listing($this->verifiedUser()), $request, 'private, no-store');
        $response->headers->set('Vary', 'Cookie');

        return $response;
    }

    public function loginGacha(Request $request, string $gachaId): JsonResponse
    {
        try {
            $response = $this->success(app(V2LoginCatalogReadService::class)->detail($gachaId, Auth::guard('v2_user')->user()), $request, 'private, no-store');
            $response->headers->set('Vary', 'Cookie');

            return $response;
        } catch (V2CatalogException $exception) {
            return $this->problem($request, $exception);
        }
    }

    public function categories(Request $request): JsonResponse
    {
        return $this->success(
            ['data' => $this->catalog->categories()],
            $request,
            (string) config('v2_catalog.master_cache_control')
        );
    }

    public function tags(Request $request): JsonResponse
    {
        return $this->success(
            ['data' => $this->catalog->tags()],
            $request,
            (string) config('v2_catalog.master_cache_control')
        );
    }

    public function presentationAssetContent(
        Request $request,
        string $assetId
    ): Response|JsonResponse {
        try {
            $asset = $this->catalog->presentationAssetContent($assetId);

            return response($asset['content'], 200, [
                'Content-Type' => $asset['mime_type'],
                'Cache-Control' => 'public, max-age=31536000, immutable',
                'ETag' => '"'.$asset['checksum'].'"',
                'X-Content-Type-Options' => 'nosniff',
                'X-Request-Id' => $this->requestId($request),
                'X-Oripa-Api-Version' => '2',
            ]);
        } catch (V2CatalogException $exception) {
            return $this->problem($request, $exception);
        }
    }

    public function index(Request $request): JsonResponse
    {
        try {
            $limit = filter_var(
                $request->query('limit', config('v2_catalog.default_page_size', 20)),
                FILTER_VALIDATE_INT
            );
            if ($limit === false) {
                throw new V2CatalogException(
                    'INVALID_PAGE_SIZE',
                    422,
                    'The requested page size is invalid.'
                );
            }
            $rankFilter = $request->query('member_rank_eligible_only', 'false');
            if (! in_array($rankFilter, ['true', 'false', '1', '0'], true)) {
                throw new V2CatalogException('CATALOG_QUERY_INVALID', 422, 'The member rank filter is invalid.');
            }
            $result = $this->catalog->list(
                $limit,
                $this->queryString($request, 'cursor'),
                $this->queryString($request, 'category'),
                $this->queryString($request, 'tag'),
                $this->verifiedUser(),
                in_array($rankFilter, ['true', '1'], true)
            );
            $authenticated = Auth::guard('v2_user')->check();
            $response = $this->success(
                $result,
                $request,
                $authenticated
                    ? 'private, no-store'
                    : $this->gachaCacheControl($result['data'])
            );
            $response->headers->set('Vary', 'Cookie');

            return $response;
        } catch (V2CatalogException $exception) {
            return $this->problem($request, $exception);
        }
    }

    public function show(Request $request, string $gachaId): JsonResponse
    {
        try {
            $data = $this->catalog->getByPublicId($gachaId);
            return $this->success(
                ['data' => $data],
                $request,
                isset($data['presentation']['purchase_right']) ? 'public, no-cache, must-revalidate' : self::DETAIL_CACHE_CONTROL
            );
        } catch (V2CatalogException $exception) {
            return $this->problem($request, $exception);
        }
    }

    public function showBySlug(Request $request, string $slug): JsonResponse
    {
        try {
            $data = $this->catalog->getBySlug($slug);
            return $this->success(
                ['data' => $data],
                $request,
                isset($data['presentation']['purchase_right']) ? 'public, no-cache, must-revalidate' : self::DETAIL_CACHE_CONTROL
            );
        } catch (V2CatalogException $exception) {
            return $this->problem($request, $exception);
        }
    }

    private function gachaCacheControl(array $items): string
    {
        foreach ($items as $item) {
            if (isset($item['presentation']['purchase_right'])) {
                return 'public, no-cache, must-revalidate';
            }
        }
        return (string) config('v2_catalog.collection_cache_control');
    }

    public function presentation(Request $request, string $gachaId): JsonResponse
    {
        try {
            $user = $this->verifiedUser();
            $response = $this->success(
                ['data' => $this->catalog->presentationState($gachaId, $user)],
                $request,
                'private, no-store'
            );
            $response->headers->set('Vary', 'Cookie');

            return $response;
        } catch (V2CatalogException $exception) {
            return $this->problem($request, $exception);
        }
    }

    private function verifiedUser(): ?\App\Models\V2\User
    {
        $user = Auth::guard('v2_user')->user();

        return $user !== null && app(\App\Domain\Identity\Services\V2SmsVerificationService::class)->isVerified($user)
            ? $user : null;
    }

    /**
     * @param array<string, mixed> $body
     */
    private function success(
        array $body,
        Request $request,
        string $cacheControl
    ): JsonResponse {
        $requestId = $this->requestId($request);

        return response()->json($body, 200, [
            'Cache-Control' => $cacheControl,
            'X-Request-Id' => $requestId,
            'X-Oripa-Api-Version' => '2',
        ]);
    }

    private function problem(
        Request $request,
        V2CatalogException $exception
    ): JsonResponse {
        $requestId = $this->requestId($request);

        return response()->json([
            'type' => 'https://oripa.example/problems/'.strtolower($exception->errorCode),
            'title' => $exception->getMessage(),
            'status' => $exception->status,
            'code' => $exception->errorCode,
            'request_id' => $requestId,
            'retryable' => false,
        ], $exception->status, [
            'Content-Type' => 'application/problem+json',
            'Cache-Control' => 'no-store',
            'X-Request-Id' => $requestId,
            'X-Oripa-Api-Version' => '2',
        ]);
    }

    private function requestId(Request $request): string
    {
        $value = $request->header('X-Request-Id');

        return is_string($value) && preg_match('/^[A-Za-z0-9._:-]{1,128}$/', $value)
            ? $value
            : (string) Str::uuid7();
    }

    private function queryString(Request $request, string $name): ?string
    {
        $value = $request->query($name);

        return is_string($value) && $value !== '' ? $value : null;
    }
}
