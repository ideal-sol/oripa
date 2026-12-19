<?php

namespace App\Http\Controllers\V2;

use App\Domain\Draw\Services\V2GameRounds;
use App\Domain\Identity\Exceptions\V2AuthenticationException;
use App\Domain\Identity\Services\V2RateLimiter;
use App\Models\V2\User;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\Auth;
use Illuminate\Support\Str;

final class V2GameController
{
    private const ID = '/\A[A-Za-z0-9-]{8,64}\z/';

    public function __invoke(Request $request, string $id, ?string $roundId = null): JsonResponse
    {
        $user = Auth::guard('v2_user')->user();
        if (! $user instanceof User) {
            throw new V2AuthenticationException('LOGIN_REQUIRED', 401, 'ログインしてください。');
        }
        $op = Str::afterLast($request->route()->getName(), '.');
        $body = $request->json()->all();
        if ($request->query() !== [] || ! $this->valid($op, $request, $body)) {
            throw new V2AuthenticationException('INVALID_GAME_INPUT', 422, '入力内容を確認してください。');
        }
        $player = $op === 'balance' ? $request->header('X-Game-Player-Key') : ($body['playerKey'] ?? '');
        if ($op !== 'session' && (! is_string($player) || strlen($player) > 128 || $player === '')) {
            throw new V2AuthenticationException('INVALID_GAME_INPUT', 422, '接続情報が必要です。');
        }
        if ($roundId !== null) {
            $body['roundId'] = $roundId;
        }
        $service = app(V2GameRounds::class);
        $id = strtolower($id);
        $key = $service->playerKey($user, $id);
        if ($op !== 'session' && ! hash_equals($key, $player)) {
            $result = $service->error('PLAYER_MISMATCH', $body);
        } elseif (in_array($op, ['session', 'balance'], true)) {
            $result = $service->connect($user, $id, $key, $op);
        } else {
            if ($op === 'spin') {
                app(V2RateLimiter::class)->assertSubject('draw_mutation', $user->public_id);
            }
            unset($body['playerKey']);
            $result = $service->run($user, $id, $op, $body);
        }

        return response()->json($result, 200, ['Cache-Control' => 'private, no-store', 'Vary' => 'Cookie',
            'X-Request-Id' => (string) Str::uuid7(), 'X-Oripa-Api-Version' => '2']);
    }

    private function valid(string $op, Request $request, array $body): bool
    {
        if ($request->isMethod('GET')) {
            return ! $body;
        }
        if (! $request->isJson() || ! is_string($body['spinRequestId'] ?? null)
            || ! preg_match(self::ID, $body['spinRequestId']) || ! isset($body['playerKey'])) {
            return false;
        }
        $k = $request->header('Idempotency-Key');
        $money = static fn ($n) => is_int($n) && $n >= 0 && $n <= 9007199254740991;
        $m = $body['multiplier'] ?? null;

        return match ($op) {
            'spin' => count($body) === 3 && $money($body['betCoin'] ?? null) && $body['betCoin'] > 0
                && $k === 'game-spin:'.$body['spinRequestId'],
            'status' => count($body) === 2 || (count($body) === 3 && Str::isUuid($body['roundId'] ?? null)),
            'end' => count($body) === 4 && $money($body['winCoin'] ?? null)
                && (is_int($m) || is_float($m)) && is_finite($m),
            'action' => count($body) === 4 && in_array($body['action'] ?? null, ['keep', 'convert'], true)
                && is_string($body['requestId'] ?? null) && preg_match(self::ID, $body['requestId'])
                && $k === 'game-action:'.$body['requestId'],
            default => false,
        };
    }
}
