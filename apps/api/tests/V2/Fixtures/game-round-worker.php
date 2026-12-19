<?php

use App\Domain\Draw\Services\V2GameRounds;
use App\Models\V2\User;
use Illuminate\Database\Events\TransactionCommitted;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Event;

require dirname(__DIR__, 3).'/vendor/autoload.php';
$app = require dirname(__DIR__, 3).'/bootstrap/app.php';
$app->make(Illuminate\Contracts\Console\Kernel::class)->bootstrap();

if (! $app->environment('testing') || ! preg_match('/^oripa_v2_mig127_race[0-9]+$/D', DB::connection()->getDatabaseName())) {
    exit(2);
}
config(['v2_draw.player_key' => str_repeat('test', 10), 'v2_draw.game_probes' => true,
    'v2_identity.origins.user' => 'https://storefront.example.test', 'v2_audit.active_hmac_key_version' => 'v1',
    'v2_audit.hmac_keys.v1' => 'base64:'.base64_encode(str_repeat('a', 32))]);
[$uid, $id, $op, $data, $pause] = json_decode(fgets(STDIN), true, flags: JSON_THROW_ON_ERROR);
DB::statement("SET search_path=round_fixture,pg_catalog,public");
DB::statement("SET lock_timeout='2s'");
$user = User::query()->findOrFail($uid);
$service = app(V2GameRounds::class);
$barrier = function (string $stage) use (&$pause) {
    if ($stage === $pause) {
        $pause = '';
        fwrite(STDOUT, $stage."\n");
        if (! fgets(STDIN)) {
            exit(3);
        }
    }
};
Event::listen(TransactionCommitted::class, function () use ($barrier) {
    if (! DB::transactionLevel()) {
        $barrier('commit');
    }
});
DB::listen(function ($q) use ($barrier) {
    if (str_starts_with($q->sql, 'insert into "game_recovery"')) {
        $barrier('before');
    }
});
DB::connection()->beforeExecuting(function ($sql, $bindings) use ($barrier) {
    if (str_starts_with($sql, 'update "game_actions"') && in_array('CONVERT_FAILED', $bindings, true)) {
        $barrier('rollback');
    }
});
fwrite(STDOUT, DB::scalar('SELECT pg_backend_pid()')."\n");
$barrier('start');
try {
    $out = match ($op) {
        'catalog' => app(\App\Domain\Catalog\Services\V2GameRead::class)->published($id, null),
        'rebuild' => ['done' => DB::transaction(fn () => DB::statement('SELECT game_rebuild_returns(?)', [$id]))],
        'reference' => DB::transaction(function () use ($id, $data) {
            $admin = \App\Models\V2\Admin::query()->findOrFail($data['admin']);
            unset($data['admin']);

            return (array) app(\App\Domain\Catalog\Services\V2GameCatalog::class)->write('Reference',
                ['parent_id' => $id], $data, $admin);
        }),
        'publish-claim' => ['completed' => app(\App\Domain\Catalog\Services\V2GameWorker::class)->complete((object) $data)],
        'probe' => DB::transaction(function () use ($user, $id, $data) {
            $admin = \App\Models\V2\Admin::query()->findOrFail($data['admin']);
            unset($data['admin']);

            return (array) app(\App\Domain\Catalog\Services\V2GameCatalog::class)->write('Probe',
                ['parent_id' => $id], ['user_id' => $user->public_id] + $data, $admin);
        }),
        'session' => $service->connect($user, $id, $service->playerKey($user, $id), 'session'),
        'external' => app(\App\Domain\PrizeShipping\Services\V2PrizeShippingService::class)
            ->exchange($user, [$data['prize']], $data['key'] ?? 'game-action:same-001', (string) Illuminate\Support\Str::uuid7()),
        default => $service->run($user, $id, $op, $data),
    };
    unset($out['playerKey']);
    fwrite(STDOUT, json_encode($out, JSON_THROW_ON_ERROR)."\n");
} catch (\App\Domain\Catalog\Exceptions\V2CatalogException $e) {
    fwrite(STDOUT, json_encode(['code' => $e->errorCode, 'status' => $e->status])."\n");
} catch (Throwable $e) {
    fwrite(STDOUT, json_encode(['failure' => $e::class, 'state' => $e->getCode()])."\n");
}
