<?php

namespace Tests\V2;

use App\Domain\Draw\Services\V2GameRounds;
use App\Domain\Identity\Enums\V2UserState;
use App\Domain\Identity\Services\V2PasswordPolicy;
use App\Domain\Point\Services\V2PointService;
use App\Models\V2\User;
use Illuminate\Support\Facades\Auth;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Str;
use Tests\V2\Fixtures\SmsVerifiedUser;

trait GameRoundsCases
{
    private function member(int $balance = 10000): User
    {
        config(['v2_draw.player_key' => str_repeat('test', 10), 'v2_draw.game_probes' => true,
            'v2_identity.origins.user' => 'https://storefront.example.test']);
        $email = 'game-'.Str::uuid().'@example.test';
        $user = SmsVerifiedUser::create(['email_display' => $email, 'email_normalized' => $email, 'email_verified_at' => now(),
            'password_hash' => app(V2PasswordPolicy::class)->hash('valid password'), 'state' => V2UserState::Active]);
        if ($balance > 0) {
            app(V2PointService::class)->grantFree($user->id, $balance, 'game-fixture-'.Str::uuid());
        }

        return $user;
    }

    private function openGame(int $price = 1000, int $points = 100): User
    {
        $this->save($this->add($price), $points);
        $this->act('publish');

        return $this->member();
    }

    private function userHttp(?User $user): string
    {
        Auth::forgetGuards();
        $this->unencryptedCookies = [];
        $this->defaultCookies = [];
        $this->flushHeaders();
        $csrf = str_repeat('a', 64);
        $this->withCredentials()->withUnencryptedCookie('__Host-oripa_user_xsrf', $csrf)
            ->withHeaders(['Origin' => 'https://storefront.example.test', 'Sec-Fetch-Site' => 'same-origin',
                'X-XSRF-TOKEN' => $csrf]);
        if ($user) {
            Auth::guard('v2_user')->setUser($user);
        }

        return '/api/v2/game-gachas/'.basename($this->url);
    }

    private function callGame(User $user, string $op, array $input = [], ?string $id = null): array
    {
        $rounds = app(V2GameRounds::class);
        $parent = $id ?? basename($this->url);

        return in_array($op, ['session', 'balance'], true)
            ? $rounds->connect($user, $parent, $rounds->playerKey($user, $parent), $op)
            : $rounds->run($user, $parent, $op, $input + ['spinRequestId' => 'spin-001']);
    }

    private function spin(User $user, string $spin = 'spin-001', int $price = 1000): array
    {
        return $this->callGame($user, 'spin', ['spinRequestId' => $spin, 'betCoin' => $price]);
    }

    private function checkEnd(User $user, array $spin, ?int $amount = null): array
    {
        return $this->callGame($user, 'end', ['spinRequestId' => $spin['spinRequestId'], 'roundId' => $spin['roundId'],
            'winCoin' => $amount ?? $spin['result']['winCoin'], 'multiplier' => 0.5]);
    }

    private function cardAction(User $user, array $spin, string $action = 'convert', string $id = 'card-001'): array
    {
        return $this->callGame($user, 'action', ['spinRequestId' => $spin['spinRequestId'],
            'roundId' => $spin['roundId'], 'action' => $action, 'requestId' => $id]);
    }

    public function test_round_http_payment_replay_and_card(): void
    {
        $user = $this->openGame();
        $url = $this->userHttp($user);
        $session = $this->getJson($url.'/session')->assertOk()->assertJsonPath('balanceCoin', 10000)
            ->assertJsonPath('publicState', 'selling')->assertJsonPath('mode', 'sale')->json();
        self::assertSame([50000, 10000, 5000, 2000, 1200, 100], array_column($session['bets'][0]['ranks'], 'threshold'));
        $body = ['playerKey' => $session['playerKey'], 'spinRequestId' => 'spin-001'];
        $this->withHeader('X-Game-Player-Key', $body['playerKey'])->getJson($url.'/balance')
            ->assertOk()->assertJsonPath('balanceSeq', 2);
        $this->postJson($url.'/spins', $body + ['betCoin' => 1000])->assertUnprocessable();
        $this->withHeader('Idempotency-Key', 'game-spin:spin-001');
        $spin = $this->postJson($url.'/spins', $body + ['betCoin' => 1000])->assertOk()
            ->assertJsonPath('outcome', 'spin_result')->assertJsonPath('balanceCoin', 9000)->json();
        self::assertSame($spin['result']['ranks'], $spin['ranks']);
        $this->postJson($url.'/rounds/status', $body)->assertJsonPath('roundId', $spin['roundId']);
        $path = $url.'/rounds/'.$spin['roundId'];
        $this->postJson($path.'/end', $body + ['winCoin' => 1.5, 'multiplier' => 1])->assertUnprocessable();
        $card = $this->postJson($path.'/end', $body + ['winCoin' => 100, 'multiplier' => 0.1])
            ->assertJsonPath('outcome', 'card_result')->assertJsonPath('card.gradeLabel', 'PSA10')
            ->assertJsonPath('rankIndex', 5)->assertJsonPath('convertAllowed', true)->json('card');
        self::assertStringStartsWith('https://storefront.example.test/api/v2/content/assets/', $card['imageUrl']);
        $this->get(parse_url($card['imageUrl'], PHP_URL_PATH))->assertOk();
        $this->withHeader('Idempotency-Key', 'game-action:card-001');
        $convert = $body + ['requestId' => 'card-001', 'action' => 'convert'];
        $ack = $this->postJson($path.'/card-action', $convert)->assertJsonPath('action', 'convert')
            ->assertJsonPath('roundPhase', 'ended')->assertJsonPath('balanceCoin', 9100)->json();
        $this->postJson($path.'/card-action', $convert)->assertJsonPath('prizeStatus', 'converted')
            ->assertJsonPath('balanceCoin', 9100);
        $this->withHeader('Idempotency-Key', 'game-spin:spin-001');
        $replay = $this->postJson($url.'/spins', $body + ['betCoin' => 1000])
            ->assertJsonPath('balanceCoin', 9100)->assertJsonPath('outcome', 'spin_result')->json();
        self::assertGreaterThan($ack['balanceSeq'], $replay['balanceSeq']);
        self::assertSame($spin['roundId'], $replay['roundId']);
        foreach (['draw_requests', 'draw_results', 'user_prizes', 'game_spin_keys', 'game_actions',
            'game_rounds', 'prize_exchange_requests'] as $table) {
            self::assertSame(1, DB::table($table)->count(), $table);
        }
        self::assertSame(9100, (int) DB::table('point_ledger_entries')->sum('amount_delta'));
        $this->getJson('/api/v2/draw-requests/'.DB::table('draw_requests')->value('public_id'))->assertNotFound();
        $this->getJson('/api/v2/me/draws')->assertOk()->assertJsonCount(0, 'items');
    }

    private function probe(User $user, string $mode, array $params = []): void
    {
        $this->mutate('/probe', ['mode' => $mode, 'user_id' => $user->public_id] + $params);
    }

    public function test_round_identity_auth_and_csrf_precede_storage(): void
    {
        $user = $this->openGame();
        $key = $this->callGame($user, 'session')['playerKey'];
        $other = $this->member();
        $url = $this->userHttp(null);
        $this->getJson($url.'/session')->assertUnauthorized()->assertJsonPath('code', 'LOGIN_REQUIRED');
        $this->userHttp($other);
        $body = ['playerKey' => $key, 'spinRequestId' => 'same-key'];
        $this->withHeader('Idempotency-Key', 'game-spin:same-key');
        $round = (string) Str::uuid7();
        $this->postJson($url.'/spins', $body + ['betCoin' => 1000])->assertJsonPath('code', 'PLAYER_MISMATCH');
        $this->postJson($url.'/rounds/status', $body)->assertJsonPath('code', 'PLAYER_MISMATCH');
        $this->postJson($url.'/rounds/'.$round.'/end', $body + ['multiplier' => 1, 'winCoin' => 0])
            ->assertJsonPath('code', 'PLAYER_MISMATCH');
        $this->withHeader('Idempotency-Key', 'game-action:card-001')->postJson($url.'/rounds/'.$round.'/card-action',
            $body + ['action' => 'keep', 'requestId' => 'card-001'])->assertJsonPath('code', 'PLAYER_MISMATCH');
        $this->withHeader('X-Game-Player-Key', $key)->getJson($url.'/balance')
            ->assertJsonPath('code', 'PLAYER_MISMATCH')->assertJsonMissingPath('balanceCoin');
        $this->withHeader('Origin', 'https://other.example.test')->postJson($url.'/rounds/status', $body)->assertForbidden();
        $this->userHttp($user);
        $this->withHeader('X-XSRF-TOKEN', 'bad')->postJson($url.'/rounds/status', $body)->assertForbidden();
        self::assertSame(0, DB::table('game_spin_keys')->count());
        self::assertSame(0, DB::table('game_mismatches')->count());
    }

    public function test_round_receipts_are_independent_and_declines_are_final(): void
    {
        $user = $this->openGame();
        $this->probe($user, 'fail_debit');
        self::assertSame('RESULT_PENDING', $this->spin($user)['code']);
        $first = DB::table('game_spin_keys')->first();
        self::assertSame('accepted', $first->state);
        self::assertSame(0, DB::table('draw_requests')->count());
        self::assertSame(10000, $this->callGame($user, 'balance')['balanceCoin']);
        $this->probe($user, 'clear');
        self::assertSame('REQUEST_MISMATCH', $this->spin($user, 'spin-001', 2000)['code']);
        self::assertSame('RESULT_PENDING', $this->callGame($user, 'status')['code']);
        self::assertEquals($first, DB::table('game_spin_keys')->first());
        $won = $this->spin($user);
        self::assertSame(9000, $won['balanceCoin']);
        self::assertSame('REQUEST_MISMATCH', $this->spin($user, 'spin-001', 2000)['code']);
        $this->probe($user, 'sms_off');
        self::assertSame('SMS_REQUIRED', $this->spin($user, 'spin-002')['code']);
        self::assertSame('REQUEST_MISMATCH', $this->spin($user, 'spin-002', 2000)['code']);
        self::assertSame('spin_result', $this->callGame($user, 'status')['outcome']);
        self::assertFalse($this->checkEnd($user, $won)['convertAllowed']);
        self::assertSame('keep', $this->cardAction($user, $won, 'keep')['action']);
        $this->probe($user, 'sms_on');
        self::assertSame('SMS_REQUIRED', $this->spin($user, 'spin-002')['code']);
        $missing = ['spinRequestId' => 'spin-003'];
        self::assertSame('ROUND_NOT_FOUND', $this->callGame($user, 'status', $missing)['code']);
        self::assertSame('ROUND_NOT_FOUND', $this->spin($user, 'spin-003', 2000)['code']);
        self::assertSame('BET_UNAVAILABLE', $this->spin($user, 'spin-004', 999)['code']);
        $other = $this->member(0);
        self::assertSame('INSUFFICIENT_BALANCE', $this->spin($other)['code']);
        self::assertSame(1, DB::table('game_rounds')->count());
        self::assertSame(1, DB::table('point_operations')->where('source_type', 'draw')->count());
    }

    public function test_round_wrong_id_precedes_retention_and_all_four_operations_expire(): void
    {
        $user = $this->openGame();
        $wrong = (string) Str::uuid7();
        $pending = ['roundId' => $wrong, 'spinRequestId' => 'missing1'];
        $this->callGame($user, 'status', $pending);
        self::assertSame(0, DB::table('game_spin_keys')->count());
        $spin = $this->spin($user);
        $this->spin($user, 'declined', 1500);
        $this->callGame($user, 'status', ['spinRequestId' => 'invalid1']);
        $this->probe($user, 'fail_debit');
        $this->spin($user, 'accepted');
        foreach (['spin-001', 'declined', 'invalid1', 'accepted'] as $name) {
            foreach (['status', 'end', 'action'] as $op) {
                $response = $this->callGame($user, $op, ['spinRequestId' => $name, 'roundId' => $wrong]);
                self::assertSame('RESULT_PENDING', $response['code']);
                self::assertSame($wrong, $response['roundId']);
                self::assertCount(5, $response);
            }
        }
        $this->checkEnd($user, $spin);
        $this->cardAction($user, $spin, 'keep');
        self::assertSame('ended', $this->callGame($user, 'status')['roundPhase']);
        self::assertSame('spin_result', $this->spin($user)['outcome']);
        DB::table('game_spin_keys')->update(['recovery_expires_at' => DB::raw('clock_timestamp()')]);
        $keys = DB::table('game_spin_keys')->orderBy('id')->get();
        foreach ([false, true] as $purge) {
            if ($purge) {
                $this->probe($user, 'purge', ['round_id' => $spin['roundId']]);
                self::assertSame(0, DB::table('game_recovery')->count());
            }
            foreach ($keys as $key) {
                foreach (['status', 'end', 'action'] as $op) {
                    $response = $this->callGame($user, $op, ['spinRequestId' => $key->spin_id, 'roundId' => $wrong]);
                    self::assertSame('RESULT_PENDING', $response['code']);
                    self::assertSame($wrong, $response['roundId']);
                    self::assertCount(5, $response);
                }
                self::assertSame('ROUND_EXPIRED', $this->spin($user, $key->spin_id)['code']);
                self::assertSame('ROUND_EXPIRED', $this->callGame($user, 'status', ['spinRequestId' => $key->spin_id])['code']);
            }
            self::assertSame('ROUND_EXPIRED', $this->checkEnd($user, $spin, 0)['code']);
            self::assertSame('ROUND_EXPIRED', $this->cardAction($user, $spin)['code']);
            self::assertEquals($keys, DB::table('game_spin_keys')->orderBy('id')->get());
        }
        self::assertSame(37, DB::table('game_mismatches')->count());
        self::assertSame(1, DB::table('game_rounds')->count());
    }

    public function test_round_sms_mismatch_failure_retry_and_declined_action_ids(): void
    {
        $user = $this->openGame();
        $spin = $this->spin($user);
        self::assertSame('playing', $this->cardAction($user, $spin)['roundPhase']);
        self::assertSame('playing', $this->cardAction($user, $spin, 'keep', 'too-early')['roundPhase']);
        $this->checkEnd($user, $spin);
        self::assertSame('choosing', $this->cardAction($user, $spin)['roundPhase']);
        self::assertSame('REQUEST_MISMATCH', $this->cardAction($user, $spin, 'keep')['code']);
        $this->probe($user, 'sms_off');
        $a = fn () => $this->cardAction($user, $spin, 'convert', 'action-a');
        self::assertSame('SMS_REQUIRED', $a()['code']);
        self::assertSame('SMS_REQUIRED', $a()['code']);
        self::assertFalse($this->callGame($user, 'status')['convertAllowed']);
        $this->probe($user, 'sms_on');
        self::assertTrue($a()['convertAllowed']);
        $this->probe($user, 'fail_exchange');
        $b = fn () => $this->cardAction($user, $spin, 'convert', 'action-b');
        self::assertSame('CONVERT_FAILED', $b()['code']);
        self::assertSame('choosing', $b()['roundPhase']);
        self::assertSame(9000, $this->callGame($user, 'balance')['balanceCoin']);
        self::assertSame(0, DB::table('prize_exchange_requests')->count());
        $this->probe($user, 'clear');
        self::assertSame(9100, $this->cardAction($user, $spin, 'convert', 'action-c')['balanceCoin']);
        self::assertSame('converted', $a()['prizeStatus']);
        self::assertSame('ended', $b()['roundPhase']);
        self::assertSame('convert', $this->cardAction($user, $spin, 'keep', 'action-d')['action']);
        self::assertSame('REQUEST_MISMATCH', $this->cardAction($user, $spin, 'convert', 'action-d')['code']);
        self::assertSame(1, DB::table('prize_exchange_requests')->count());
        $two = $this->spin($user, 'spin-002');
        self::assertFalse($this->checkEnd($user, $two, 0)['convertAllowed']);
        self::assertFalse($this->checkEnd($user, $two)['convertAllowed']);
        self::assertTrue($this->cardAction($user, $two)['prizeActions']['convert']);
        $shipping = app(\App\Domain\PrizeShipping\Services\V2PrizeShippingService::class);
        $shipping->exchange($user, [DB::table('user_prizes')->where('status', 'stored')->value('public_id')],
            'game-action:action-c', (string) Str::uuid7());
        self::assertNull($this->cardAction($user, $two)['action']);
        self::assertSame('converted', $this->cardAction($user, $two)['prizeStatus']);
    }

    public function test_round_publication_history_compatibility_recovery_and_terminal_states(): void
    {
        $user = $this->member();
        $parent = basename($this->url);
        $session = fn () => $this->callGame($user, 'session');
        $this->save($this->add(2000), 213);
        $this->reserve();
        foreach (['reserved', 'cancelled'] as $state) {
            try {
                $session();
                self::fail($state);
            } catch (\App\Domain\Identity\Exceptions\V2AuthenticationException $e) {
                self::assertSame(404, $e->status);
            }
            if ($state === 'reserved') {
                $this->act('cancel');
            }
        }
        $this->act('publish');
        $first = $session();
        $original = $this->settings['build_id'];
        $spin = $this->spin($user, 'spin-001', 2000);
        self::assertSame(8000, $spin['balanceCoin']);
        $this->mutate('', ['daily_limit' => 1] + $this->settings, 200, 'PUT');
        self::assertSame($first['stateVersion'], $session()['stateVersion']);
        $this->act('pause');
        $paused = $session();
        self::assertSame('paused', $paused['publicState']);
        self::assertGreaterThan($first['stateVersion'], $paused['stateVersion']);
        self::assertSame('BET_UNAVAILABLE', $this->spin($user, 'paused01', 2000)['code']);
        $this->act('resume');
        self::assertGreaterThan($paused['stateVersion'], $session()['stateVersion']);
        $rescue = $this->build('rescue');
        $reserve = ['recovery_id' => $rescue];
        $this->mutate('/recovery', $reserve, 409);
        $this->confirmBuild($original, $rescue);
        $this->mutate('/recovery', $reserve);
        $unsupported = $this->send(self::REG.'/builds', ['game_id' => $this->game, 'version' => 'future',
            'interface_versions' => [2], 'memo' => null])->assertOk()->json('data.id');
        $this->act('switch', 409, ['build_id' => $unsupported]);
        foreach (range(1, 4) as $n) {
            $next = $this->build('edition-'.$n);
            $this->act('switch', 409, ['build_id' => $next]);
            $this->confirmBuild($next);
            $this->act('switch', 409, ['build_id' => $next]);
            $this->confirmBuild($next, $rescue);
            $this->act('switch', 200, ['build_id' => $next]);
            self::assertSame('edition-'.$n, $session()['gameVersion']);
            self::assertSame('NOT_ELIGIBLE', $this->spin($user, 'blocked-'.$n, 2000)['code']);
            self::assertSame($spin['gameVersion'], $this->callGame($user, 'status')['gameVersion']);
        }
        $this->act('switch', 409, ['build_id' => $original]);
        $this->confirmBuild($original, $rescue);
        $this->act('switch', 200, ['build_id' => $original]);
        self::assertCount(5, DB::table('game_exposures')->where('parent_id', $parent)->get());
        $this->mutate('/recovery', ['recovery_id' => null], 409);
        $this->confirmBuild($original);
        $this->mutate('/recovery', ['recovery_id' => null]);
        $this->act('end');
        self::assertSame($first['gamePath'], $session()['gamePath']);
        self::assertSame('recovery', $this->callGame($this->member(), 'session')['mode']);
        $this->mutate('/recovery', $reserve);
        $last = $session();
        self::assertSame('mine/rescue', $last['gamePath']);
        self::assertSame('ended', $last['publicState']);
        self::assertSame([false], array_column((array) $last['bets']->all(), 'available'));
        self::assertSame('BET_UNAVAILABLE', $this->spin($user, 'afterend', 2000)['code']);
        self::assertSame('ROUND_NOT_FOUND', $this->callGame($user, 'status', ['spinRequestId' => 'unsent01'])['code']);
        self::assertSame('NOT_ELIGIBLE', $this->callGame($user, 'status', ['spinRequestId' => 'blocked-1'])['code']);
        $card = $this->checkEnd($user, $spin);
        self::assertSame(213, $card['scoreCoin']);
        self::assertSame($first['gameVersion'], $card['gameVersion']);
        self::assertSame($card, $this->callGame($user, 'status'));
        self::assertSame(8213, $this->cardAction($user, $spin)['balanceCoin']);
        self::assertSame(8213, $this->spin($user, 'spin-001', 2000)['balanceCoin']);
        $overview = $this->getJson(self::REG.'/lifecycle')->assertOk()->json();
        self::assertSame([$parent], collect($overview['builds'])->firstWhere('build_id', $original)['last']);
        self::assertSame([$parent], collect($overview['builds'])->firstWhere('build_id', $rescue)['recovery']);
        self::assertNotEmpty($overview['confirmations'][0]['formats']);
    }

    public function test_round_worker_rechecks_and_retirement_waits_for_all_deadlines(): void
    {
        $user = $this->openGame();
        $old = $this->settings['build_id'];
        $new = $this->build('replacement');
        $this->spin($user);
        $schedule = ['build_id' => $new, 'scheduled_at' => now()->addHour()->toISOString()];
        $this->act('switch', 409, $schedule);
        $this->confirmBuild($new);
        $this->act('switch', 200, $schedule);
        $this->send(self::REG.'/builds/'.$new, ['expected_revision' => 1, 'enabled' => false], 'PUT')->assertConflict();
        $claim = $this->due();
        $other = $this->build('other');
        DB::table('game_exposures')->insert(['parent_id' => basename($this->url), 'build_id' => $other,
            'last_use' => DB::raw('clock_timestamp()')]);
        self::assertTrue(app(\App\Domain\Catalog\Services\V2GameWorker::class)->complete($claim));
        self::assertSame('incompatible', DB::table('game_schedules')->value('reason'));
        $this->revision = $this->detail()['revision'];
        $this->confirmBuild($new);
        $this->act('switch', 200, ['build_id' => $new]);
        $url = self::REG.'/builds/'.$old;
        $this->send($url, ['expected_revision' => 1, 'enabled' => false], 'PUT')->assertOk();
        $queue = fn () => $this->send($url.'/retire', ['expected_revision' => 2, 'transition' => 'pending', 'files_removed' => false]);
        $queue()->assertConflict();
        DB::table('game_builds')->where('id', $old)->update(['stopped_at' => DB::raw("clock_timestamp()-interval '31 days'")]);
        $queue()->assertConflict();
        DB::table('game_spin_keys')->update(['recovery_expires_at' => DB::raw('clock_timestamp()')]);
        $queue()->assertOk();
        foreach (['pending', 'deleted'] as $state) {
            $this->mutate('', $this->settings, 409, 'PUT');
            $this->act('switch', 409, ['build_id' => $old]);
            $this->mutate('/recovery', ['recovery_id' => $old], 409);
            $this->send($url, ['expected_revision' => 3, 'enabled' => true], 'PUT')->assertConflict();
            if ($state === 'pending') {
                $done = ['expected_revision' => 3, 'transition' => 'deleted'];
                $this->send($url.'/retire', $done + ['files_removed' => false])->assertConflict();
                $this->send($url.'/retire', $done + ['files_removed' => true])->assertOk();
            }
        }
        self::assertSame('deleted', DB::table('game_builds')->where('id', $old)->value('removal'));
    }

    public function test_round_fixed_prize_name_grade_shipping_cancel_and_permanent_history(): void
    {
        $user = $this->openGame();
        $inventory = app(\App\Domain\Catalog\Services\V2CardInventoryService::class);
        $before = DB::table('prize_inventories')->orderBy('id')->get();
        $tier = DB::table('catalog_gachas')->where('gacha_type', 'game')->first();
        $prize = DB::table('catalog_prizes')->where('gacha_id', $tier->id)->value('public_id');
        $this->probe($user, 'fixed', ['tier_id' => $tier->public_id, 'prize_id' => $prize, 'seed' => 42]);
        self::assertSame(42, $this->callGame($user, 'session')['seed']);
        $spin = $this->spin($user);
        self::assertSame($spin['roundId'], DB::table('game_fixed_wins')->value('round_id'));
        self::assertFalse(DB::table('draw_requests')->value('is_qa_draw'));
        self::assertEquals($before, DB::table('prize_inventories')->orderBy('id')->get());
        self::assertSame(1, collect($inventory->cards($this->context)['items'])->firstWhere('external_id', 'CARD-001')['stored']);
        $record = DB::table('game_rounds')->first();
        DB::table('catalog_gacha_version_prize_display')->where('gacha_version_prize_id', DB::table('user_prizes')
            ->where('id', $record->user_prize_id)->value('gacha_version_prize_id'))
            ->update(['revision' => 2, 'display_name' => 'Corrected', 'grade_label' => null]);
        $card = $this->checkEnd($user, $spin);
        self::assertSame('PSA10', $card['card']['gradeLabel']);
        self::assertSame('Corrected', $card['card']['name']);
        $this->probe($user, 'clear');
        app(\App\Domain\Draw\Services\V2DrawService::class)->create($user,
            '0198a001-0000-7000-8000-000000000011', 1, 'mixed-draw-0001', (string) Str::uuid7());
        $this->probe($user, 'shipping_minimum');
        config(['v2_prize_shipping.address_hmac_key' => 'base64:'.base64_encode(str_repeat('p', 32))]);
        $shipping = app(\App\Domain\PrizeShipping\Services\V2PrizeShippingService::class);
        $address = $shipping->createAddress($user, ['recipient_name' => '検証用受取人', 'postal_code' => '000-0000',
            'prefecture' => '検証県', 'city' => '検証市', 'street' => '検証町', 'building' => null, 'phone_number' => '000-0000-0000'], (string) Str::uuid7());
        $owned = DB::table('user_prizes')->where('id', $record->user_prize_id)->value('public_id');
        $request = $shipping->createShippingRequest($user, $address['id'], [$owned], (string) Str::uuid7(), (string) Str::uuid7());
        $admin = \App\Models\V2\Admin::query()->firstOrFail();
        self::assertSame('shipping', $this->cardAction($user, $spin)['prizeStatus']);
        $read = function (string $status) use ($shipping, $user, $owned, $request, $admin) {
            self::assertCount(2, $shipping->prizes($user, null, 20)['items']);
            self::assertNotEmpty($shipping->prizeDetail($user, $owned));
            self::assertNotEmpty($shipping->adminShippingRequests(null, 20, $status)['items']);
            self::assertSame('CARD-001', $shipping->adminShippingDetail($admin, $request['id'], (string) Str::uuid7())['items'][0]['external_id']);
            self::assertNotEmpty($shipping->adminShippingCsvRows($admin, [$request['id']], (string) Str::uuid7())[0]['商品名']);
        };
        $read('requested');
        $shipping->transitionShipping($admin, $request['id'], 'canceled', null, null, 'test', (string) Str::uuid7());
        $again = $this->cardAction($user, $spin, 'convert', 'second-id');
        self::assertSame('held', $again['prizeStatus']);
        self::assertSame('ended', $this->checkEnd($user, $spin)['roundPhase']);
        self::assertSame('ended', $again['roundPhase']);
        $this->probe($user, 'expire', ['round_id' => $record->id]);
        $this->artisan('v2:game-gachas:purge')->assertSuccessful();
        $read('canceled');
        self::assertSame(0, DB::table('game_recovery')->count());
        self::assertEquals($record, DB::table('game_rounds')->first());
        self::assertSame(1, DB::table('game_fixed_wins')->count());
        self::assertSame(1, DB::table('game_details')->where('id', $record->detail_id)->count());
    }

    public function test_round_balance_faults_do_not_change_results_or_leave_partial_pairs(): void
    {
        $user = $this->openGame();
        $spin = $this->spin($user);
        DB::unprepared("CREATE FUNCTION block_game_balance() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN RAISE EXCEPTION 'unavailable'; END $$;
            CREATE TRIGGER unavailable BEFORE UPDATE ON game_balances FOR EACH ROW EXECUTE FUNCTION block_game_balance()");
        foreach (['session', 'balance'] as $op) {
            try {
                $this->callGame($user, $op);
                self::fail('Required balance unavailable');
            } catch (\App\Domain\Identity\Exceptions\V2AuthenticationException $e) {
                self::assertSame(503, $e->status);
            }
        }
        foreach ([$this->spin($user), $this->spin($user, 'spin-002'), $this->callGame($user, 'status')] as $pending) {
            self::assertSame('RESULT_PENDING', $pending['code']);
            self::assertArrayNotHasKey('balanceCoin', $pending);
            self::assertArrayNotHasKey('balanceSeq', $pending);
        }
        self::assertSame(1, DB::table('game_rounds')->count());
        self::assertSame('accepted', DB::table('game_spin_keys')->where('spin_id', 'spin-002')->value('state'));
        $this->checkEnd($user, $spin);
        $ack = $this->cardAction($user, $spin);
        self::assertSame('converted', $ack['prizeStatus']);
        self::assertArrayNotHasKey('balanceCoin', $ack);
        self::assertArrayNotHasKey('balanceSeq', $ack);
        DB::statement('DROP TRIGGER unavailable ON game_balances');
        self::assertSame(9100, $this->spin($user)['balanceCoin']);
        self::assertSame(8100, $this->spin($user, 'spin-002')['balanceCoin']);
    }

    public function test_round_lease_fencing_and_failed_finalization(): void
    {
        $user = $this->openGame();
        $this->probe($user, 'hold_exchange');
        $spin = $this->spin($user);
        $this->checkEnd($user, $spin);
        $convert = fn () => $this->cardAction($user, $spin);
        self::assertSame('RESULT_PENDING', $convert()['code']);
        $receipt = DB::table('game_actions')->first();
        $this->probe($user, 'sms_off');
        foreach ([$convert(), $this->callGame($user, 'status'), $this->checkEnd($user, $spin),
            $this->cardAction($user, $spin, 'keep', 'action-b'), $this->cardAction($user, $spin, 'convert', 'action-c')] as $result) {
            self::assertSame('RESULT_PENDING', $result['code']);
            self::assertArrayNotHasKey('balanceCoin', $result);
        }
        self::assertSame('REQUEST_MISMATCH', $this->cardAction($user, $spin, 'keep')['code']);
        self::assertEquals([$receipt], DB::table('game_actions')->get()->all());
        $this->probe($user, 'sms_on');
        DB::table('game_actions')->update(['lease_until' => DB::raw('clock_timestamp()')]);
        self::assertSame('card_result', $this->callGame($user, 'status')['outcome']);
        self::assertSame('choosing', $convert()['roundPhase']);
        self::assertNull(DB::table('game_actions')->value('token'));
        $this->probe($user, 'clear');
        $this->probe($user, 'fail_exchange');
        DB::unprepared("CREATE FUNCTION block_game_skip() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN IF NEW.state='skipped' THEN RAISE EXCEPTION 'test'; END IF; RETURN NEW; END $$;
            CREATE TRIGGER block_game_skip BEFORE UPDATE ON game_actions FOR EACH ROW EXECUTE FUNCTION block_game_skip()");
        $retry = fn () => $this->cardAction($user, $spin, 'convert', 'action-b');
        self::assertSame('RESULT_PENDING', $retry()['code']);
        self::assertSame('RESULT_PENDING', $retry()['code']);
        self::assertSame(1, DB::table('game_actions')->where('state', 'pending')->count());
        self::assertSame(0, DB::table('prize_exchange_requests')->count());
        DB::statement('DROP TRIGGER block_game_skip ON game_actions');
        $shipping = app(\App\Domain\PrizeShipping\Services\V2PrizeShippingService::class);
        $shipping->exchange($user, [DB::table('user_prizes')->value('public_id')], 'game-action:action-b', (string) Str::uuid7());
        DB::table('game_actions')->where('state', 'pending')->update(['lease_until' => DB::raw('clock_timestamp()')]);
        $ack = $retry();
        self::assertSame('ended', $ack['roundPhase']);
        self::assertNull($ack['action']);
        self::assertSame('converted', $ack['prizeStatus']);
        self::assertSame(9100, $ack['balanceCoin']);
        self::assertSame(2, DB::table('game_actions')->where('state', 'skipped')->count());
    }

    public function test_round_deadlines_no_wallet_auto_conversion_and_session_boundary(): void
    {
        $user = $this->openGame();
        $zero = $this->member(0);
        self::assertSame(0, $this->callGame($zero, 'session')['balanceCoin']);
        self::assertSame(2, $this->callGame($zero, 'balance')['balanceSeq']);
        DB::table('game_spin_keys')->insert(['user_id' => $user->id, 'parent_id' => basename($this->url),
            'spin_id' => 'deadline', 'state' => 'accepted', 'request_hash' => hash('sha256', 'previous'),
            'first_received_at' => DB::raw("clock_timestamp()-interval '5 min'"),
            'recovery_expires_at' => DB::raw("clock_timestamp()+interval '30 days'")]);
        self::assertSame('ROUND_NOT_FOUND', $this->spin($user, 'deadline', 2000)['code']);
        self::assertTrue(DB::scalar("SELECT finalized_at=first_received_at+interval '5 min' FROM game_spin_keys"));
        $this->probe($user, 'clear');
        $this->probe($user, 'short_storage');
        $spin = $this->spin($user);
        self::assertSame('spin_result', $spin['outcome']);
        config(['v2_prize_shipping.seven_day_auto_convert_enabled' => true]);
        $deadline = \Carbon\CarbonImmutable::parse(DB::table('user_prizes')->value('storage_expires_at'));
        self::assertLessThan(15, now()->diffInSeconds($deadline));
        $this->travelTo($deadline->addMinute());
        try {
            self::assertSame(1, app(\App\Domain\PrizeShipping\Services\V2PrizeShippingService::class)->autoExchangeExpired()['processed']);
        } finally {
            $this->travelBack();
        }
        self::assertSame('converted', $this->callGame($user, 'status')['prizeStatus']);
        self::assertNull($this->cardAction($user, $spin)['action']);
        self::assertSame('ended', $this->checkEnd($user, $spin)['roundPhase']);
        DB::table('game_parents')->update(['publish_end_at' => DB::raw("clock_timestamp()+interval '0.5 second'")]);
        $before = $this->callGame($user, 'session');
        usleep(550000);
        $after = $this->callGame($user, 'session');
        self::assertSame('recovery', $after['mode']);
        self::assertSame($before['stateVersion'] + 1, $after['stateVersion']);
        self::assertSame($after['stateVersion'], $this->callGame($zero, 'session')['stateVersion']);
        self::assertSame('BET_UNAVAILABLE', $this->spin($user, 'new-spin')['code']);
    }

    public function test_round_same_request_ids_are_scoped_to_member_parent_and_round(): void
    {
        $user = $this->openGame();
        $two = $this->member();
        foreach ([$user, $two] as $player) {
            foreach (['spin-001', 'spin-002'] as $id) {
                $spin = $this->spin($player, $id);
                $this->checkEnd($player, $spin);
                self::assertSame('convert', $this->cardAction($player, $spin)['action']);
            }
        }
        $first = $this->callGame($user, 'session')['playerKey'];
        $id = $this->send(self::ROOT, $this->settings)->assertOk()->json('data.id');
        $this->url = self::ROOT.'/'.$id;
        $this->revision = 1;
        $this->save($this->add(1000), 100);
        $this->act('publish');
        self::assertNotSame($first, $this->callGame($user, 'session')['playerKey']);
        $spin = $this->spin($user);
        $this->checkEnd($user, $spin);
        self::assertSame(7300, $this->cardAction($user, $spin)['balanceCoin']);
        self::assertSame(5, DB::table('prize_exchange_requests')->count());
        self::assertSame(5, DB::table('idempotency_records')->where('scope', 'game.prize.exchange')->count());
    }

    private function gameLot(
        User $user,
        string $pointType,
        int $remainingAmount,
        int $reservedAmount,
        ?\Carbon\CarbonImmutable $expiresAt,
        bool $legacyNoExpiry = false
    ): void {
        $operationId = DB::table('point_operations')->insertGetId([
            'public_id' => (string) Str::uuid7(),
            'user_id' => $user->id,
            'operation_type' => $pointType.'_grant',
            'business_key' => 'point.read.lot:'.Str::uuid7(),
            'source_type' => 'admin_adjustment',
            'source_id' => null,
            'actor_type' => 'system',
            'actor_id' => null,
            'is_qa' => false,
            'qa_draw_execution_id' => null,
            'occurred_at' => now(),
            'business_date' => now()->setTimezone('Asia/Tokyo')->toDateString(),
            'metadata' => '{}',
            'created_at' => now(),
        ]);
        DB::table('point_lots')->insert([
            'user_id' => $user->id,
            'grant_operation_id' => $operationId,
            'point_type' => $pointType,
            'granted_amount' => $remainingAmount,
            'remaining_amount' => $remainingAmount,
            'reserved_amount' => $reservedAmount,
            'granted_at' => now(),
            'expire_at' => $expiresAt?->toIso8601String(),
            'legacy_no_expiry' => $legacyNoExpiry,
        ]);
    }

    public function test_round_reserved_wallet_and_keep_before_external_exchange(): void
    {
        $this->openGame();
        $user = $this->member(0);
        DB::table('wallets')->insert(['user_id' => $user->id, 'paid_balance' => 1000, 'free_balance' => 700,
            'paid_reserved_balance' => 100, 'free_reserved_balance' => 200, 'lock_version' => 0,
            'created_at' => now(), 'updated_at' => now()]);
        $this->gameLot($user, 'paid', 1000, 100, now()->toImmutable()->addYear());
        $this->gameLot($user, 'free', 700, 200, now()->toImmutable()->addDay());
        self::assertSame(1400, $this->callGame($user, 'session')['balanceCoin']);
        $spin = $this->spin($user);
        self::assertSame(400, $spin['balanceCoin']);
        self::assertSame(500, DB::table('draw_requests')->value('consumed_free_points'));
        self::assertSame(500, DB::table('draw_requests')->value('consumed_paid_points'));
        self::assertSame('INSUFFICIENT_BALANCE', $this->spin($user, 'next-spin')['code']);
        $this->checkEnd($user, $spin);
        DB::unprepared("CREATE FUNCTION no_action() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN RAISE EXCEPTION 'test'; END $$;
            CREATE TRIGGER no_action BEFORE INSERT ON game_actions FOR EACH ROW EXECUTE FUNCTION no_action()");
        $keep = fn () => $this->cardAction($user, $spin, 'keep');
        self::assertSame('RESULT_PENDING', $keep()['code']);
        self::assertSame(0, DB::table('game_actions')->count());
        DB::statement('DROP TRIGGER no_action ON game_actions');
        self::assertSame('keep', $keep()['action']);
        self::assertSame('keep', $this->cardAction($user, $spin, 'convert', 'late-001')['action']);
        $prize = DB::table('user_prizes')->sole();
        DB::table('user_prizes')->update(['status' => 'exchange_processing']);
        self::assertSame('RESULT_PENDING', $keep()['code']);
        self::assertSame('RESULT_PENDING', $this->callGame($user, 'status')['code']);
        DB::table('user_prizes')->update(['status' => 'stored']);
        app(\App\Domain\PrizeShipping\Services\V2PrizeShippingService::class)
            ->exchange($user, [$prize->public_id], 'game-action:card-001', (string) Str::uuid7());
        self::assertSame('converted', $keep()['prizeStatus']);
        self::assertSame('keep', $keep()['action']);
        self::assertSame(500, $keep()['balanceCoin']);
    }

    public function test_round_recovery_after_removal_multiple_tabs_and_unfinished_receipts(): void
    {
        $this->save($path = $this->add(1000), 100);
        $this->importOther($this->add(2000));
        $this->act('publish');
        $user = $this->member();
        $old = $this->spin($user);
        $this->mutate($path.'/remove', []);
        $this->act('publish');
        self::assertSame('BET_UNAVAILABLE', $this->spin($user, 'inactive')['code']);
        $new = $this->build('current');
        $this->confirmBuild($new);
        $this->act('switch', 200, ['build_id' => $new]);
        $second = $this->spin($user, 'tab-b-01', 2000);
        $this->probe($user, 'fail_debit');
        self::assertSame('RESULT_PENDING', $this->spin($user, 'accepted', 2000)['code']);
        self::assertSame('BET_UNAVAILABLE', $this->spin($user, 'rejected')['code']);
        $this->probe($user, 'clear');
        $this->confirmBuild($this->settings['build_id']);
        $this->act('switch', 200, ['build_id' => $this->settings['build_id']]);
        $this->act('end');
        self::assertSame('mine/2026-12-14.1', $this->callGame($user, 'session')['gamePath']);
        foreach ([$old, $second] as $saved) {
            $lookup = $this->callGame($user, 'status', ['spinRequestId' => $saved['spinRequestId']]);
            foreach (['roundId', 'betCoin', 'gameVersion', 'ranks', 'result'] as $field) {
                self::assertSame($saved[$field], $lookup[$field]);
            }
            self::assertSame($saved['gameVersion'], $this->checkEnd($user, $saved)['gameVersion']);
        }
        self::assertNull($this->checkEnd($user, $second)['card']['gradeLabel']);
        self::assertSame('keep', $this->cardAction($user, $old, 'keep')['action']);
        self::assertSame('convert', $this->cardAction($user, $second)['action']);
        self::assertSame('BET_UNAVAILABLE', $this->callGame($user, 'status', ['spinRequestId' => 'rejected'])['code']);
        self::assertSame('RESULT_PENDING', $this->callGame($user, 'status', ['spinRequestId' => 'accepted'])['code']);
        DB::table('game_spin_keys')->update(['recovery_expires_at' => DB::raw('clock_timestamp()')]);
        self::assertSame('recovery', $this->callGame($user, 'session')['mode']);
        self::assertSame('ROUND_EXPIRED', $this->callGame($user, 'status')['code']);
        self::assertSame('ROUND_NOT_FOUND', $this->callGame($this->member(), 'status')['code']);
    }

    public function test_round_unpublished_expired_schedule_and_admin_authority(): void
    {
        $user = $this->member();
        $missing = function () use ($user) {
            try {
                $this->callGame($user, 'session');
                self::fail('No actual publication');
            } catch (\App\Domain\Identity\Exceptions\V2AuthenticationException $e) {
                self::assertSame(404, $e->status);
            }
        };
        $missing();
        $this->save($this->add(1000));
        $this->reserve();
        $job = $this->due();
        DB::table('game_parents')->update(['publish_end_at' => DB::raw("clock_timestamp()-interval '30 seconds'")]);
        app(\App\Domain\Catalog\Services\V2GameWorker::class)->complete($job);
        self::assertSame('expired', DB::table('game_schedules')->value('status'));
        $this->revision = $this->detail()['revision'];
        $missing();
        $this->act('end');
        $missing();
        self::assertSame(0, DB::table('game_exposures')->count());
        $params = ['mode' => 'fail_exchange', 'user_id' => $user->public_id, 'expected_revision' => $this->revision];
        $this->send($this->url.'/probe', $params)->assertOk();
        $this->postJson($this->url.'/probe', $params)->assertOk()->assertJsonPath('idempotent_replay', true);
        self::assertSame(1, DB::table('game_events')->where('action', 'Probe')->count());
        $this->send($this->url.'/probe', $params)->assertConflict();
        DB::table('admins')->where('id', $this->context->adminId)->update(['role' => 'operator']);
        $this->getJson(self::REG.'/lifecycle')->assertForbidden();
        foreach (['/probe', '/confirm', '/recovery'] as $path) {
            $this->send($this->url.$path, $params)->assertForbidden();
        }
        $this->send(self::REG.'/builds/'.$this->settings['build_id'].'/retire', $params)->assertForbidden();
        self::assertSame(1, DB::table('game_events')->where('action', 'Probe')->count());
    }

    public function test_round_no_seed_and_exchange_confirmation(): void
    {
        $user = $this->openGame();
        $this->probe($user, 'fail_exchange', ['seed' => 10]);
        self::assertSame(10, $this->callGame($user, 'session')['seed']);
        $environment = app()->environment();
        try {
            app()->instance('env', 'production');
            self::assertArrayNotHasKey('seed', $this->callGame($user, 'session'));
            self::assertSame([], \App\Domain\Catalog\Services\V2GameProbe::modes(basename($this->url), $user->id));
        } finally {
            app()->instance('env', $environment);
        }
        $this->probe($user, 'clear');
        $spin = $this->spin($user);
        $this->checkEnd($user, $spin);
        $this->probe($user, 'sms_off');
        self::assertSame('SMS_REQUIRED', $this->cardAction($user, $spin)['code']);
        $this->probe($user, 'sms_on');
        self::assertTrue($this->cardAction($user, $spin)['convertAllowed']);
        self::assertSame('convert', $this->cardAction($user, $spin, 'convert', 'action-b')['action']);
        self::assertSame('converted', $this->cardAction($user, $spin)['prizeStatus']);
        self::assertSame(9100, $this->cardAction($user, $spin)['balanceCoin']);
        self::assertSame(1, DB::table('prize_exchange_requests')->count());
    }

    public function test_round_one_unit_ticket_and_non_integral_fifth_threshold(): void
    {
        $path = $this->add(1001);
        app(\App\Domain\ContentContact\Services\V2ContentContactAdminService::class)->createManagedBanner(
            $this->context, ['external_id' => 'B'] + $this->bannerInput, (string) Str::uuid7());
        $file = $this->file("管理ID,交換ポイント,原価,確率\nCARD-001,1202,1,0.0000000001\nB,100,0,99.9999999999");
        $plan = $this->send($this->url.$path.'/preview', ['expected_revision' => $this->revision] + $file)
            ->assertOk()->assertJsonPath('errors', [])->json();
        $this->mutate($path.'/import', $file + ['plan_checksum' => $plan['plan_checksum']]);
        $this->act('publish');
        $user = $this->member();
        foreach ([0 => 1202, 1 => 100, 999999999999 => 100] as $ticket => $score) {
            app()->instance(\App\Domain\Draw\Services\V2CryptographicRandomSource::class,
                new \App\Domain\Draw\Services\V2CryptographicRandomSource(fn () => $ticket));
            $spin = $this->spin($user, 'ticket-'.$ticket, 1001);
            self::assertSame(1202, $spin['ranks'][4]['threshold']);
            self::assertSame(100, $spin['ranks'][5]['threshold']);
            self::assertSame($score, $spin['result']['winCoin']);
            self::assertSame($ticket === 0 ? 4 : 5, $spin['result']['rankIndex']);
            self::assertNull($this->checkEnd($user, $spin)['card']['gradeLabel']);
        }
        self::assertSame(0, DB::table('game_fixed_wins')->count());
    }

    public function test_review_preflight_uses_the_exact_combination_without_mutating_it(): void
    {
        $this->openGame();
        $base = $this->settings['build_id'];
        $current = $this->detail()['current_id'];
        $sale = $this->build('second');
        $rescue = $this->build('rescue');
        $future = $this->send(self::REG.'/builds', ['game_id' => $this->game, 'version' => 'unsupported',
            'interface_versions' => [2], 'memo' => null])->assertOk()->json('data.id');
        $check = function () {
            $counts = fn () => array_map(fn ($t) => DB::table($t)->count(),
                ['game_confirmations', 'game_events', 'game_releases', 'game_schedules']);
            $before = $counts();
            $response = $this->send($this->url.'/preflight', ['expected_revision' => $this->revision])->assertOk();
            self::assertSame($before, $counts());
            self::assertSame($this->revision, $response->json('revision'));

            return implode(' ', $response->json('issues'));
        };
        $choose = fn ($build) => $this->mutate('', ['build_id' => $build] + $this->settings, 200, 'PUT');
        self::assertSame('', $check());
        $choose($future);
        self::assertStringContainsString('販売版が通信仕様1に未対応', $check());
        $this->act('publish', 409);
        $this->reserve(409);
        $choose($sale);
        self::assertStringContainsString('ゲームと版', $check());
        $this->act('publish', 409);
        $this->reserve(409);
        $this->confirmBuild($sale, $rescue);
        self::assertStringContainsString('互換確認', $check());
        $this->confirmBuild($base, $rescue);
        $this->mutate('/recovery', ['recovery_id' => $rescue]);
        self::assertSame('', $check());
        $this->mutate('/recovery', ['recovery_id' => null]);
        self::assertStringContainsString('互換確認', $check());
        $this->act('publish', 409);

        $measures = array_fill_keys(['sale_storage', 'sale_rounds', 'open_frames', 'sale_interface',
            'recovery_storage', 'recovery_rounds', 'recovery_interface'], []);
        $payload = ['sale_id' => $sale, 'recovery_id' => null, 'source_ids' => [$base],
            'confirmed' => true, 'measures' => $measures];
        $this->send($this->url.'/confirm', ['expected_revision' => $this->revision - 1] + $payload)->assertConflict();
        $this->mutate('/confirm', ['source_ids' => []] + $payload, 409);
        $this->mutate('/confirm', ['confirmed' => false] + $payload, 422);
        $this->mutate('/confirm', ['measures' => ['sale_storage' => ['c']] + $measures] + $payload, 422);
        self::assertSame(2, DB::table('game_confirmations')->count());
        $this->confirmBuild($sale);
        self::assertSame('', $check());
        $this->send(self::REG.'/builds/'.$sale, ['expected_revision' => 1, 'enabled' => false], 'PUT')->assertOk();
        self::assertStringContainsString('販売版は使用できません', $check());
        $this->act('publish', 409);
        $this->reserve(409);
        self::assertSame($current, $this->detail()['current_id']);
        self::assertSame(0, DB::table('game_schedules')->count());
        $this->send(self::REG.'/builds/'.$sale, ['expected_revision' => 2, 'enabled' => true], 'PUT')->assertOk();
        self::assertSame('', $check());
        $this->act('publish');
        self::assertNotSame($current, $this->detail()['current_id']);
    }

    public function test_review_confirmation_time_round_trips_as_utc_with_microseconds(): void
    {
        $this->openGame();
        $sale = $this->build('confirmed');
        $this->confirmBuild($sale);
        $row = DB::table('game_confirmations')->sole();
        $read = fn () => $this->getJson(self::REG.'/lifecycle')->assertOk()->json('confirmations.0');
        $valid = static function (string $value): bool {
            $format = 'Y-m-d\TH:i:s.u\Z';
            $date = \DateTimeImmutable::createFromFormat('!'.$format, $value, new \DateTimeZone('UTC'));

            return $date && $date->format($format) === $value;
        };
        self::assertFalse($valid('2026-12-19 14:01:56.852347+09'));
        self::assertFalse($valid('2026-02-30T00:00:00.000000Z'));
        $item = $read();
        self::assertTrue($valid($item['confirmed_at']));
        self::assertSame((new \DateTimeImmutable($row->confirmed_at))->format('U.u'),
            (new \DateTimeImmutable($item['confirmed_at']))->format('U.u'));
        self::assertSame($row->actor, $item['actor']);
        self::assertSame($sale, $item['sale_id']);
        self::assertSame([$this->settings['build_id']], $item['source_ids']);
        self::assertSame(json_decode($row->measures, true), $item['measures']);
        self::assertSame($item, $read());

        $copy = (array) $row;
        unset($copy['id']);
        $copy['confirmed_at'] = '2026-12-20 00:00:00.125456+09';
        DB::table('game_confirmations')->insert($copy);
        self::assertSame('2026-12-19T15:00:00.125456Z', $read()['confirmed_at']);
        self::assertEquals($row, DB::table('game_confirmations')->find($row->id));
    }

    public function test_review_shared_spin_limit_and_recovery_after_lost_response(): void
    {
        // Laravel's test clock advances the array store, but not a Redis server's TTL.
        config(['cache.limiter' => 'array']);
        $this->app->forgetInstance(\Illuminate\Cache\RateLimiter::class);
        $this->openGame();
        $user = $this->member(100000);
        $other = $this->member();
        $this->freezeTime();
        $url = $this->userHttp($user);
        $key = $this->getJson($url.'/session')->assertOk()->json('playerKey');
        for ($i = 1; $i <= 19; ++$i) {
            $this->withHeader('Idempotency-Key', (string) Str::uuid7())
                ->postJson('/api/v2/gachas/0198a001-0000-7000-8000-000000000011/draws', ['draw_count' => 1])->assertOk();
        }
        $totals = fn () => [
            DB::table('game_spin_keys')->where('user_id', $user->id)->count(),
            DB::table('draw_requests')->where('user_id', $user->id)->count(),
            DB::table('draw_results')->where('user_id', $user->id)->count(),
            DB::table('user_prizes')->where('user_id', $user->id)->count(),
            DB::table('point_ledger_entries')->where('user_id', $user->id)->count(),
            (int) DB::table('point_ledger_entries')->where('user_id', $user->id)->sum('amount_delta'),
        ];
        $before = $totals();
        $send = fn ($id, $player) => $this->withHeader('Idempotency-Key', 'game-spin:'.$id)
            ->postJson($url.'/spins', ['spinRequestId' => $id, 'playerKey' => $player, 'betCoin' => 1000]);
        $lost = $send('spin-020', $key)->assertOk()->assertJsonPath('outcome', 'spin_result')->json('roundId');
        foreach (['spin-020', 'spin-021'] as $id) {
            $refused = $send($id, $key)->assertStatus(429)->assertJsonPath('code', 'RATE_LIMITED')
                ->assertJsonPath('retryable', true)->assertJsonPath('retry_after_seconds', 60)->assertHeader('Retry-After', '60');
        }
        self::assertFalse(DB::table('game_spin_keys')->where('spin_id', 'spin-021')->exists());
        self::assertSame([1, 1, 1, 1, 1, -1000], array_map(fn ($a, $b) => $a - $b, $totals(), $before));
        $after = $totals();
        $this->postJson($url.'/rounds/status', ['playerKey' => $key, 'spinRequestId' => 'spin-020'])
            ->assertOk()->assertJsonPath('roundId', $lost);
        $otherKey = $this->getJson($this->userHttp($other).'/session')->assertOk()->json('playerKey');
        $send('spin-020', $otherKey)->assertOk()->assertJsonPath('outcome', 'spin_result');
        $this->userHttp($user);
        $this->travel(61)->seconds();
        $send('spin-020', $key)->assertOk()->assertJsonPath('roundId', $lost);
        self::assertSame($after, $totals());
        $this->travelBack();
    }

    public function test_review_fixed_prize_is_bound_to_the_current_table(): void
    {
        $this->save($path = $this->add(1000), 100);
        $this->save($other = $this->add(2000), 100);
        $this->act('publish');
        $user = $this->member(30000);
        $tier = DB::table('catalog_gachas')->where('public_id', basename($path))->first();
        $prizes = fn () => DB::table('catalog_prizes')->where('gacha_id', $tier->id)->orderBy('id')->pluck('public_id');
        $a = ['tier_id' => $tier->public_id, 'prize_id' => $prizes()->first()];
        $reject = function (array $fixed) use ($user) {
            $before = DB::table('game_probes')->orderBy('id')->get();
            $count = DB::table('game_events')->count();
            $this->mutate('/probe', ['mode' => 'fixed', 'user_id' => $user->public_id] + $fixed, 422);
            self::assertEquals($before, DB::table('game_probes')->orderBy('id')->get());
            self::assertSame($count, DB::table('game_events')->count());
        };
        $this->probe($user, 'fixed', $a);
        $probe = DB::table('game_probes')->sole();
        $reject(['tier_id' => basename($other)] + $a);
        $won = $this->spin($user);
        self::assertSame($probe->id, DB::table('game_fixed_wins')->sole()->probe_id);
        self::assertFalse(DB::table('draw_requests')->sole()->is_qa_draw);
        $sale = $this->build('other-build');
        foreach ([$sale, $this->settings['build_id']] as $i => $build) {
            $this->confirmBuild($build);
            $this->act('switch', 200, ['build_id' => $build]);
            $spin = $this->spin($user, 'spin-build-'.$i);
            self::assertSame($probe->id, DB::table('game_fixed_wins')->where('round_id', $spin['roundId'])->value('probe_id'));
        }
        self::assertSame(0, DB::table('game_events')->where('action', 'ProbeStale')->count());
        $this->act('reset');
        $this->importOther($path);
        $b = ['tier_id' => $tier->public_id, 'prize_id' => $prizes()->last()];
        self::assertNotSame($a, $b);
        $reject($b);
        $this->act('publish');
        self::assertStringContainsString('再設定', DB::table('game_events')->where('action', 'ProbeStale')->sole()->detail);
        $reject($a);
        $totals = fn () => [DB::table('game_rounds')->count(), DB::table('draw_requests')->count(),
            DB::table('draw_results')->count(), DB::table('user_prizes')->count(), DB::table('game_fixed_wins')->count(),
            DB::table('point_ledger_entries')->count(), DB::table('point_lots')->sum('remaining_amount')];
        $unchanged = $totals();
        foreach (['spin', 'spin', 'status'] as $op) {
            $result = $this->callGame($user, $op, ['spinRequestId' => 'spin-old', 'betCoin' => 1000]);
            self::assertSame('BET_UNAVAILABLE', $result['code']);
            self::assertSame($unchanged, $totals());
        }
        self::assertSame('refused', DB::table('game_spin_keys')->where('spin_id', 'spin-old')->sole()->state);
        self::assertSame($won['roundId'], $this->spin($user)['roundId']);
        self::assertSame($won['roundId'], $this->callGame($user, 'status')['roundId']);
        $this->checkEnd($user, $won);
        self::assertSame('convert', $this->cardAction($user, $won)['action']);
        $this->probe($user, 'fixed', $b);
        $fresh = $this->spin($user, 'spin-new');
        $fixed = DB::table('game_fixed_wins')->where('round_id', $fresh['roundId'])->sole();
        self::assertSame($b['prize_id'], DB::table('game_probes')->find($fixed->probe_id)->prize_id);
        self::assertSame($b['prize_id'], DB::table('game_rounds as r')->join('user_prizes as u', 'u.id', '=', 'r.user_prize_id')
            ->join('catalog_gacha_version_prizes as v', 'v.id', '=', 'u.gacha_version_prize_id')
            ->join('catalog_prizes as p', 'p.id', '=', 'v.prize_id')->where('r.id', $fresh['roundId'])->value('p.public_id'));
        $this->probe($user, 'clear');
        self::assertSame('spin_result', $this->spin($user, 'spin-clear')['outcome']);
        self::assertSame(4, DB::table('game_fixed_wins')->count());
        self::assertSame('BET_UNAVAILABLE', $this->spin($user, 'spin-old')['code']);
        $this->probe($user, 'fixed', $b);
        $this->mutate($path.'/remove', []);
        $this->reserve();
        $claim = $this->due();
        self::assertTrue(app(\App\Domain\Catalog\Services\V2GameWorker::class)->complete($claim));
        self::assertSame(2, DB::table('game_events')->where('action', 'ProbeStale')->count());
        $before = $totals();
        self::assertSame('BET_UNAVAILABLE', $this->spin($user, 'spin-gone')['code']);
        self::assertSame($before, $totals());
    }

    public function test_review_probe_scope_clear_and_real_sms_state(): void
    {
        $a = $this->openGame();
        $b = $this->member();
        $sms = app(\App\Domain\Identity\Services\V2SmsVerificationService::class);
        $phones = fn () => DB::table('user_phone_numbers')->where('user_id', $a->id)->orderBy('id')->get(['id', 'revoked_at']);
        $before = $phones();
        $p = $this->url;
        $q = self::ROOT.'/'.$this->send(self::ROOT, $this->settings)->assertOk()->json('data.id');
        $spin = $this->spin($a);
        $this->checkEnd($a, $spin);
        $this->probe($a, 'sms_off');
        $this->probe($a, 'shipping_minimum');
        self::assertTrue($sms->isVerified($a));
        self::assertFalse($this->callGame($a, 'status')['convertAllowed']);
        self::assertSame('SMS_REQUIRED', $this->spin($a, 'spin-off')['code']);
        self::assertSame('SMS_REQUIRED', $this->cardAction($a, $spin)['code']);
        self::assertSame('spin_result', $this->spin($b)['outcome']);
        $rev = $this->revision;
        $this->url = $q;
        $this->revision = 1;
        $this->save($path = $this->add(1000), 100);
        $this->act('publish');
        self::assertSame('spin_result', $this->spin($a)['outcome']);
        $this->url = $p;
        $this->revision = $rev;
        $this->probe($a, 'clear');
        self::assertTrue($this->callGame($a, 'status')['convertAllowed']);
        $this->probe($a, 'sms_off');
        $this->probe($a, 'sms_on');
        self::assertTrue($this->callGame($a, 'status')['convertAllowed']);
        self::assertSame('choosing', $this->cardAction($a, $spin)['roundPhase']);
        self::assertEquals($before, $phones());

        $phone = DB::table('user_phone_numbers')->where('user_id', $a->id);
        (clone $phone)->update(['revoked_at' => now()->subMinute()]);
        $revoked = $phones();
        $this->probe($a, 'sms_on');
        self::assertEquals($revoked, $phones());
        self::assertFalse($sms->isVerified($a));
        self::assertSame('SMS_REQUIRED', $this->spin($a, 'spin-revoked')['code']);
        self::assertSame('SMS_REQUIRED', $this->cardAction($a, $spin, 'convert', 'other-action')['code']);
        self::assertSame('keep', $this->cardAction($a, $spin, 'keep', 'keep-action')['action']);
        self::assertSame(0, DB::table('prize_exchange_requests')->count());
        $probes = DB::table('game_probes')->get()->keyBy('id');
        $events = DB::table('game_events')->where('action', 'Probe')->get();
        self::assertSame(6, $events->count());
        foreach ($events as $event) {
            [$mode, $id] = explode(' ', $event->detail);
            self::assertSame($mode, $probes[$id]->mode);
            self::assertSame($a->id, $probes[$id]->user_id);
            self::assertSame(basename($p), $event->parent_id);
            self::assertSame(DB::table('admins')->find($this->context->adminId)->public_id, $event->actor);
        }
    }

    public function test_review_shipping_probe_requires_all_prizes_in_the_same_scope(): void
    {
        $policy = app(\App\Domain\PrizeShipping\Services\V2ShippingMinimumPointService::class);
        $shipping = app(\App\Domain\PrizeShipping\Services\V2PrizeShippingService::class);
        $a = $this->openGame();
        $b = $this->member();
        $update = fn ($amount, $rev) => $policy->update($this->context, (string) Str::uuid7(),
            ['minimum_points' => (string) $amount, 'expected_revision' => $rev]);
        $setting = fn () => DB::table('shipping_minimum_point_settings')->sole();
        $update(500, $setting()->revision);
        $before = $setting();
        $prize = function ($user, $spinId) {
            $id = $this->spin($user, $spinId)['roundId'];

            return DB::table('user_prizes')->find(DB::table('game_rounds')->find($id)->user_prize_id);
        };
        $p1 = $prize($a, 'spin-001');
        $p2 = $prize($a, 'spin-002');
        $pa = $prize($a, 'spin-003');
        $pb = $prize($b, 'spin-001');
        app(\App\Domain\Draw\Services\V2DrawService::class)->create($a,
            '0198a001-0000-7000-8000-000000000011', 1, 'normal-review-key', (string) Str::uuid7());
        $ordinary = DB::table('user_prizes')->orderByDesc('id')->first();
        [$p, $rev] = [$this->url, $this->revision];
        $this->url = self::ROOT.'/'.$this->send(self::ROOT, $this->settings)->assertOk()->json('data.id');
        $this->revision = 1;
        $this->save($this->add(1000), 100);
        $this->act('publish');
        $q = $prize($a, 'spin-001');
        [$this->url, $this->revision] = [$p, $rev];
        $blocked = static function ($items, $min) use ($policy) {
            try {
                $policy->shippingSnapshot($items);
                self::fail('A shipment below the minimum was accepted.');
            } catch (\App\Domain\PrizeShipping\Exceptions\V2PrizeShippingException $e) {
                self::assertSame('SHIPPING_MINIMUM_POINTS_NOT_MET', $e->errorCode);
                self::assertSame((string) $min, $e->details['minimum_points']);
            }
        };
        $blocked([$p1], 500);
        $this->probe($a, 'shipping_minimum');
        self::assertEquals($before, $setting());
        self::assertSame(1, $policy->shippingSnapshot([$pa])['applied_minimum_points_snapshot']);
        $blocked([$q], 500);
        $blocked([$pb], 500);
        $blocked([$q, $pa], 500);
        $blocked([(object) ['id' => $pa->id, 'exchange_point_snapshot' => 0]], 1);
        foreach ([[$ordinary], [$ordinary, $pa]] as $items) {
            if (array_sum(array_column($items, 'exchange_point_snapshot')) < 500) {
                $blocked($items, 500);
            } else {
                self::assertSame(500, $policy->shippingSnapshot($items)['applied_minimum_points_snapshot']);
            }
        }
        $environment = app()->environment();
        try {
            app()->instance('env', 'production');
            $blocked([$pa], 500);
        } finally {
            app()->instance('env', $environment);
        }
        config(['v2_draw.game_probes' => false]);
        $blocked([$pa], 500);
        config(['v2_draw.game_probes' => true]);
        config(['v2_prize_shipping.address_hmac_key' => 'base64:'.base64_encode(str_repeat('p', 32))]);
        $address = $shipping->createAddress($a, ['recipient_name' => '検証用受取人', 'postal_code' => '000-0000',
            'prefecture' => '検証県', 'city' => '検証市', 'street' => '検証町', 'building' => null, 'phone_number' => '000-0000-0000'], (string) Str::uuid7());
        $shipping->createShippingRequest($a, $address['id'], [$p1->public_id, $p2->public_id], (string) Str::uuid7(), (string) Str::uuid7());
        $sent = DB::table('shipping_requests')->sole();
        self::assertSame(200, $sent->selected_point_total_snapshot);
        self::assertSame(1, $sent->applied_minimum_points_snapshot);
        self::assertSame($before->revision, $sent->applied_setting_revision);

        $update(700, $before->revision);
        $changed = $setting();
        $this->probe($a, 'clear');
        $this->probe($a, 'clear');
        $blocked([$pa], 700);
        self::assertEquals($changed, $setting());
        self::assertEquals($sent, DB::table('shipping_requests')->sole());
        $count = DB::table('game_events')->count();
        DB::beginTransaction();
        try {
            $this->probe($a, 'shipping_minimum');
            self::assertSame(1, $policy->shippingSnapshot([$pa])['applied_minimum_points_snapshot']);
        } finally {
            DB::rollBack();
        }
        $blocked([$pa], 700);
        self::assertEquals($changed, $setting());
        self::assertSame($count, DB::table('game_events')->count());
    }

    public function test_review_probes_cannot_cross_parents_or_grant_verification(): void
    {
        $user = $this->openGame();
        $tier = DB::table('catalog_gachas')->where('game_parent_id', basename($this->url))->sole();
        $target = ['tier_id' => $tier->public_id, 'prize_id' => DB::table('catalog_prizes')
            ->where('gacha_id', $tier->id)->sole()->public_id];
        $this->probe($user, 'fixed', $target);
        $original = DB::table('game_probes')->sole();
        $this->url = self::ROOT.'/'.$this->send(self::ROOT, $this->settings)->assertOk()->json('data.id');
        $this->revision = 1;
        $this->save($this->add(1000), 100);
        $this->act('publish');
        $this->mutate('/probe', ['mode' => 'fixed', 'user_id' => $user->public_id] + $target, 422);
        self::assertEquals($original, DB::table('game_probes')->sole());
        self::assertSame(1, DB::table('game_events')->where('action', 'Probe')->count());
        $email = 'unverified-'.Str::uuid().'@example.test';
        $unverified = User::query()->create(['email_display' => $email, 'email_normalized' => $email,
            'email_verified_at' => now(), 'password_hash' => app(V2PasswordPolicy::class)->hash('valid password'),
            'state' => V2UserState::Active]);
        $this->probe($unverified, 'sms_on');
        self::assertFalse(DB::table('user_phone_numbers')->where('user_id', $unverified->id)->exists());
        self::assertSame('SMS_REQUIRED', $this->spin($unverified)['code']);
        $this->probe($user, 'sms_off', ['seed' => 42]);
        $environment = app()->environment();
        try {
            app()->instance('env', 'production');
            self::assertArrayNotHasKey('seed', $this->callGame($user, 'session'));
            self::assertSame('spin_result', $this->spin($user)['outcome']);
        } finally {
            app()->instance('env', $environment);
        }
        self::assertSame(0, DB::table('game_fixed_wins')->count());
    }
}
