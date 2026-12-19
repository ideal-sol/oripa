<?php

namespace Tests\V2;

use App\Models\V2\User;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Str;

trait GameConcurrencyCases
{
    private function startRoundWorker(User $user, string $op, array $data, string $pause = ''): object
    {
        $proc = proc_open([PHP_BINARY, __DIR__.'/Fixtures/game-round-worker.php'],
            [['pipe', 'r'], ['pipe', 'w'], STDERR], $pipes);
        stream_set_timeout($pipes[1], 12);
        fwrite($pipes[0], json_encode([$user->id, basename($this->url), $op, $data, $pause])."\n");
        $pid = (int) fgets($pipes[1]);
        self::assertGreaterThan(0, $pid);
        if ($pause) {
            self::assertSame($pause."\n", fgets($pipes[1]));
        }

        return (object) compact('proc', 'pipes', 'pid');
    }

    private function resumeRoundWorker(object $worker): array
    {
        if (proc_get_status($worker->proc)['running']) {
            @fwrite($worker->pipes[0], "resume\n");
        }
        fclose($worker->pipes[0]);
        $line = fgets($worker->pipes[1]);
        self::assertNotFalse($line);
        fclose($worker->pipes[1]);
        self::assertSame(0, proc_close($worker->proc));

        return json_decode($line, true, flags: JSON_THROW_ON_ERROR);
    }

    private function waitOnRow(object $worker): void
    {
        for ($i = 0; $i < 100; $i++) {
            if (DB::scalar('SELECT cardinality(pg_blocking_pids(?)) > 0', [$worker->pid])) {
                return;
            }
            usleep(10000);
        }
        self::fail('Worker did not block');
    }

    private function raceFixture(): User
    {
        if (! preg_match('/^oripa_v2_mig127_race[0-9]+$/D', DB::connection()->getDatabaseName())) {
            self::markTestSkipped('Committed fixtures require a dedicated fresh migration 127 race database.');
        }
        self::assertTrue(app()->environment('testing'));
        $this->save($this->add(1000), 100);
        $this->importOther($this->add(2000));
        $this->act('publish');
        $user = $this->member(60000);
        // A test-only clock in this database, advanced independently of the waiting sessions.
        DB::unprepared("CREATE SCHEMA round_fixture;
            CREATE TABLE round_fixture.moment(t timestamptz NOT NULL);
            INSERT INTO round_fixture.moment VALUES(date_trunc('day',clock_timestamp(),'Asia/Tokyo')+interval '23:54:59');
            CREATE FUNCTION round_fixture.clock_timestamp() RETURNS timestamptz LANGUAGE sql VOLATILE
                AS 'SELECT t FROM round_fixture.moment';
            SET search_path=round_fixture,pg_catalog,public");
        DB::commit();

        return $user;
    }

    private function elapse(string $amount): void
    {
        DB::update('UPDATE round_fixture.moment SET t=t+?::interval', [$amount]);
    }

    public function test_committed_round_waiters_use_the_clock_after_all_locks(): void
    {
        $user = $this->raceFixture();
        $zero = $this->member(0);
        $a = $this->startRoundWorker($zero, 'session', [], 'start');
        $b = $this->startRoundWorker($zero, 'session', []);
        $sequences = [$this->resumeRoundWorker($a)['balanceSeq'], $this->resumeRoundWorker($b)['balanceSeq']];
        sort($sequences);
        self::assertSame([1, 2], $sequences);
        $data = ['spinRequestId' => 'twin-001', 'betCoin' => 1000];
        $a = $this->startRoundWorker($user, 'spin', $data, 'commit');
        $b = $this->startRoundWorker($user, 'spin', $data, 'commit');
        self::assertSame('accepted', DB::table('game_spin_keys')->sole()->state);
        self::assertSame($this->resumeRoundWorker($b)['roundId'], $this->resumeRoundWorker($a)['roundId']);
        self::assertSame(1, DB::table('game_rounds')->count());
        $data['spinRequestId'] = 'twin-002';
        $a = $this->startRoundWorker($user, 'spin', $data, 'before');
        $b = $this->startRoundWorker($user, 'status', $data);
        $this->waitOnRow($b);
        self::assertSame('RESULT_PENDING', $this->resumeRoundWorker($b)['code']);
        self::assertSame(58000, $this->resumeRoundWorker($a)['balanceCoin']);
        self::assertSame(58000, $this->callGame($user, 'status', $data)['balanceCoin']);
        $data['spinRequestId'] = 'twin-003';
        $a = $this->startRoundWorker($user, 'spin', $data, 'commit');
        $this->elapse('299 seconds');
        DB::beginTransaction();
        DB::table('wallets')->where('user_id', $user->id)->lockForUpdate()->first();
        fwrite($a->pipes[0], "go\n");
        $this->waitOnRow($a);
        $this->elapse('1 second');
        DB::commit();
        self::assertSame('ROUND_NOT_FOUND', $this->resumeRoundWorker($a)['code']);
        self::assertSame('ROUND_NOT_FOUND', $this->spin($user, 'twin-003', 2000)['code']);
        self::assertSame(58000, $this->callGame($user, 'balance')['balanceCoin']);
        DB::table('game_parents')->update(['daily_limit' => 1]);
        self::assertSame('NOT_ELIGIBLE', $this->spin($user, 'twin-004')['code']);
        DB::beginTransaction();
        DB::table('wallets')->where('user_id', $user->id)->lockForUpdate()->first();
        $a = $this->startRoundWorker($user, 'spin', ['spinRequestId' => 'next-001', 'betCoin' => 1000]);
        $this->waitOnRow($a);
        $b = $this->startRoundWorker($user, 'spin', ['spinRequestId' => 'next-002', 'betCoin' => 2000]);
        $this->waitOnRow($b);
        $this->elapse('1 second');
        DB::commit();
        self::assertSame(57000, $this->resumeRoundWorker($a)['balanceCoin']);
        self::assertSame('NOT_ELIGIBLE', $this->resumeRoundWorker($b)['code']);
        self::assertSame(2, DB::table('game_rounds')->distinct()->count('business_day'));
        DB::table('game_parents')->update(['daily_limit' => 0]);
        DB::statement("UPDATE round_fixture.moment SET t=(SELECT max(expire_at) FROM point_lots)-interval '1 second'");
        foreach (['points' => 'INSUFFICIENT_BALANCE', 'sale' => 'BET_UNAVAILABLE'] as $edge => $code) {
            if ($edge === 'sale') {
                DB::table('game_parents')->update(['publish_end_at' => DB::raw("clock_timestamp()+interval '1 second'")]);
            }
            DB::beginTransaction();
            DB::table('wallets')->where('user_id', $user->id)->lockForUpdate()->first();
            $a = $this->startRoundWorker($user, 'spin', ['spinRequestId' => 'edge-'.$edge, 'betCoin' => 1000]);
            $this->waitOnRow($a);
            $this->elapse('1 second');
            DB::commit();
            self::assertSame($code, $this->resumeRoundWorker($a)['code']);
        }
        self::assertSame(0, $this->callGame($user, 'balance')['balanceCoin']);
        self::assertSame(57000, (int) DB::table('point_ledger_entries')->sum('amount_delta'));
        self::assertSame(3, DB::table('user_prizes')->count());
        $export = app(\App\Domain\Catalog\Services\V2CardInventoryService::class)->snapshotExport();
        $items = stream_get_contents($export['stream']);
        fclose($export['stream']);
        self::assertStringContainsString('CARD-001', $items);
    }

    private function setRoundHold(User $user, int $prize): void
    {
        $paymentId = DB::table('payments')->insertGetId([
            'public_id' => (string) Str::uuid7(),
            'user_id' => $user->id,
            'provider_code' => 'fixture',
            'status' => 'succeeded',
            'amount' => 100,
            'currency' => 'JPY',
            'paid_point_amount' => 100,
            'free_point_amount' => 0,
            'plan_name_snapshot' => 'Fixture',
            'plan_code_snapshot' => 'fixture',
            'succeeded_at' => now(),
            'points_granted_at' => now(),
            'metadata' => '{}',
            'created_at' => now(),
            'updated_at' => now(),
        ]);
        $adjustmentId = DB::table('payment_adjustments')->insertGetId([
            'public_id' => (string) Str::uuid7(),
            'payment_id' => $paymentId,
            'type' => 'chargeback',
            'status' => 'manual_review',
            'amount' => 100,
            'currency' => 'JPY',
            'requested_at' => now(),
            'manual_review_at' => now(),
            'created_at' => now(),
            'updated_at' => now(),
        ]);
        DB::table('payment_adjustment_prize_actions')->insert([
            'payment_adjustment_id' => $adjustmentId,
            'user_prize_id' => $prize,
            'action_type' => 'hold',
            'status' => 'completed',
            'requested_at' => now(),
            'mail_status' => 'not_requested',
            'created_at' => now(),
            'updated_at' => now(),
        ]);
    }

    public function test_committed_action_fences_process_loss_and_competing_owners(): void
    {
        $user = $this->raceFixture();
        $total = 60000;
        foreach (['hold', 'sms', 'revoked', 'exact', 'late', 'racing', 'killed', 'external', 'skip', 'rollback', 'expired'] as $scenario) {
            $spin = $this->spin($user, 'spin-'.$scenario);
            $total -= 1000;
            self::assertSame($total, $spin['balanceCoin'], $scenario);
            $this->checkEnd($user, $spin);
            $id = $spin['roundId'];
            $prize = DB::table('game_rounds')->find($id)->user_prize_id;
            $prizeKey = DB::table('user_prizes')->find($prize)->public_id;
            $request = ['spinRequestId' => $spin['spinRequestId'], 'roundId' => $id,
                'action' => 'convert', 'requestId' => 'same-001'];
            $retry = fn () => $this->callGame($user, 'action', $request);
            $status = fn () => $this->callGame($user, 'status', $request);
            $actions = DB::table('game_actions')->where('round_id', $id);
            if ($scenario === 'rollback') {
                $this->probe($user, 'fail_exchange');
                $a = $this->startRoundWorker($user, 'action', $request, 'rollback');
                $peers = [];
                foreach (['status', 'end', 'action', 'keep', 'external'] as $op) {
                    $peers[] = $peer = $this->startRoundWorker($user, $op === 'keep' ? 'action' : $op,
                        ($op === 'keep' ? ['requestId' => 'other-01', 'action' => 'keep'] : []) + $request + ['prize' => $prizeKey, 'key' => 'rollback-key-001']);
                    $this->waitOnRow($peer);
                }
                foreach ($peers as $n => $peer) {
                    $result = $this->resumeRoundWorker($peer);
                    self::assertSame($n === 4 ? '55P03' : 'RESULT_PENDING', $result['state'] ?? $result['code']);
                }
                self::assertSame('CONVERT_FAILED', $this->resumeRoundWorker($a)['code']);
                self::assertSame('choosing', $retry()['roundPhase']);
                $this->probe($user, 'clear');
                self::assertSame('skipped', $actions->sole()->state);
                continue;
            }
            $a = $this->startRoundWorker($user, 'action', $request, 'commit');
            $original = $actions->sole();
            self::assertSame('pending', $original->state);
            if ($scenario === 'hold') {
                $this->setRoundHold($user, $prize);
            } elseif ($scenario === 'sms' || $scenario === 'revoked') {
                $this->probe($user, 'sms_off');
            }
            foreach ([$status(), $this->checkEnd($user, $spin), $retry(), $this->cardAction($user, $spin, 'keep'),
                $this->cardAction($user, $spin)] as $reply) {
                self::assertSame('RESULT_PENDING', $reply['code'], $scenario);
                self::assertArrayNotHasKey('balanceSeq', $reply);
            }
            self::assertSame('REQUEST_MISMATCH', $this->cardAction($user, $spin, 'keep', 'same-001')['code']);
            self::assertEquals($original, $actions->sole());
            if ($scenario === 'hold' || $scenario === 'sms') {
                if ($scenario === 'hold') {
                    DB::table('payment_adjustment_prize_actions')->where('user_prize_id', $prize)->update(['status' => 'failed']);
                } else {
                    $this->probe($user, 'sms_on');
                }
                $total += 100;
                self::assertSame($total, $this->resumeRoundWorker($a)['balanceCoin']);
                self::assertSame('convert', $retry()['action']);
                self::assertSame('done', $actions->sole()->state);
            } elseif ($scenario === 'expired') {
                $this->elapse('30 days');
                self::assertSame('ROUND_EXPIRED', $this->resumeRoundWorker($a)['code']);
                self::assertEquals($original, $actions->sole());
            } else {
                if ($scenario === 'revoked') {
                    self::assertSame('SMS_REQUIRED', $this->resumeRoundWorker($a)['code']);
                    $this->probe($user, 'sms_on');
                    self::assertTrue($retry()['convertAllowed']);
                } elseif ($scenario === 'external') {
                    $this->resumeRoundWorker($this->startRoundWorker($user, 'external', ['prize' => $prizeKey]));
                    $total += 100;
                    self::assertSame('converted', $status()['prizeStatus']);
                    self::assertNull($this->resumeRoundWorker($a)['action']);
                    self::assertNull($retry()['action']);
                } elseif ($scenario === 'killed') {
                    proc_terminate($a->proc, 9);
                    proc_close($a->proc);
                    $this->elapse('31 seconds');
                } else {
                    $this->elapse($scenario === 'exact' ? '30 seconds' : '31 seconds');
                    if ($scenario === 'racing') {
                        $b = $this->startRoundWorker($user, 'status', $request, 'start');
                        fwrite($b->pipes[0], "go\n");
                    }
                    if ($scenario === 'skip') {
                        self::assertSame('card_result', $status()['outcome']);
                    }
                    self::assertSame('choosing', $this->resumeRoundWorker($a)['roundPhase']);
                    if ($scenario === 'racing') {
                        self::assertSame('card_result', $this->resumeRoundWorker($b)['outcome']);
                    }
                }
                self::assertSame($total, $retry()['balanceCoin']);
                self::assertSame('skipped', $actions->sole()->state);
                self::assertNull($actions->sole()->token);
            }
            self::assertSame($total, (int) DB::table('point_lots')->sum('remaining_amount'));
            self::assertSame($total, (int) DB::table('point_ledger_entries')->sum('amount_delta'));
        }
        self::assertSame(3, DB::table('prize_exchange_requests')->count());
        self::assertSame(2, DB::table('game_actions')->where('state', 'done')->count());
        self::assertSame(3, DB::table('user_prizes')->where('status', 'converted')->count());
    }

    public function test_committed_retention_and_build_deletion_edges(): void
    {
        $user = $this->raceFixture();
        $old = $this->settings['build_id'];
        $spin = $this->spin($user);
        $next = $this->build('new-format');
        $this->confirmBuild($next);
        $this->act('switch', 200, ['build_id' => $next]);
        $url = self::REG.'/builds/'.$old;
        $this->send($url, ['expected_revision' => 1, 'enabled' => false], 'PUT')->assertOk();
        $queue = fn () => $this->send($url.'/retire', ['expected_revision' => 2, 'transition' => 'pending', 'files_removed' => false]);
        $this->elapse('5 minutes');
        self::assertSame($spin['roundId'], $this->callGame($user, 'status')['roundId']);
        $this->elapse('30 days -5 minutes -1 microsecond');
        self::assertSame($spin['roundId'], $this->spin($user)['roundId']);
        self::assertSame($spin['roundId'], $this->callGame($user, 'status')['roundId']);
        self::assertSame('card_result', $this->checkEnd($user, $spin)['outcome']);
        self::assertSame('keep', $this->cardAction($user, $spin, 'keep')['action']);
        $this->elapse('1 microsecond');
        $keys = DB::table('game_spin_keys')->get();
        foreach ([false, true] as $purge) {
            if ($purge) {
                self::assertSame(1, \App\Domain\Catalog\Services\V2GameProbe::purge());
            }
            foreach ([$this->spin($user), $this->callGame($user, 'status'), $this->checkEnd($user, $spin),
                $this->cardAction($user, $spin, 'keep')] as $response) {
                self::assertSame('ROUND_EXPIRED', $response['code']);
            }
            self::assertEquals($keys, DB::table('game_spin_keys')->get());
        }
        $this->elapse('1 day -1 microsecond');
        $queue()->assertConflict();
        $this->elapse('1 microsecond');
        $connection = DB::getDefaultConnection();
        config(['database.connections.build_guard' => config('database.connections.'.$connection)]);
        $observer = DB::connection('build_guard');
        $observer->statement("SET lock_timeout='100ms'");
        DB::beginTransaction();
        $queue()->assertOk();
        try {
            $observer->transaction(fn () => $observer->table('game_builds')->where('id', $old)->lockForUpdate()->first());
            self::fail('Publication must wait for the removal decision.');
        } catch (\Illuminate\Database\QueryException $failure) {
            self::assertSame('55P03', $failure->getCode());
        }
        DB::commit();
        DB::disconnect('build_guard');
        $this->act('switch', 409, ['build_id' => $old]);
        $this->act('switch', 409, ['build_id' => $old, 'scheduled_at' => now()->addHour()->toISOString()]);
        foreach (['game_spin_keys', 'game_rounds'] as $table) {
            try {
                DB::transaction(fn () => DB::table($table)->delete());
                self::fail('Permanent data removed');
            } catch (\Illuminate\Database\QueryException $error) {
                self::assertSame('P0001', $error->getCode());
            }
        }
    }


    private function replacePrize(string $path): void
    {
        $content = app(\App\Domain\ContentContact\Services\V2ContentContactAdminService::class);
        $asset = $content->uploadBannerAsset($this->context, $this->image(), (string) Str::uuid7());
        $content->createManagedBanner($this->context, ['external_id' => 'SECOND', 'asset_id' => $asset['id']] + $this->bannerInput, (string) Str::uuid7());
        $file = $this->file("管理ID,交換ポイント,確率,原価\nSECOND,100,100,1");
        $plan = $this->send($this->url.$path.'/preview', ['expected_revision' => $this->revision] + $file)
            ->assertOk()->assertJsonPath('errors', [])->json();
        $this->mutate($path.'/import', $file + ['plan_checksum' => $plan['plan_checksum']]);
    }

    public function test_committed_probe_and_publication_serialize_in_both_orders(): void
    {
        $user = $this->raceFixture();
        $tier = DB::table('catalog_gachas')->where('game_parent_id', basename($this->url))->orderBy('id')->first();
        $fixed = ['tier_id' => $tier->public_id, 'mode' => 'fixed',
            'prize_id' => DB::table('catalog_prizes')->where('gacha_id', $tier->id)->value('public_id')];
        $params = ['admin' => $this->context->adminId];
        $path = '/tiers/'.$tier->public_id;
        $this->replacePrize($path);
        DB::beginTransaction();
        $this->act('publish');
        $blocked = $this->startRoundWorker($user, 'probe', $params + $fixed + ['expected_revision' => $this->revision - 1]);
        $this->waitOnRow($blocked);
        DB::commit();
        self::assertSame('GAME_CONFLICT', $this->resumeRoundWorker($blocked)['code']);
        $this->mutate('/probe', $fixed + ['user_id' => $user->public_id], 422);
        self::assertSame(0, DB::table('game_probes')->count());

        $this->save($path, 100);
        $scheduled = \Carbon\CarbonImmutable::parse(DB::scalar('select clock_timestamp()'))->addHour()->toISOString();
        $this->act('schedule', 200, ['scheduled_at' => $scheduled]);
        $claim = $this->due();
        $prize = DB::table('catalog_prizes')->where('gacha_id', $tier->id)->orderByDesc('id')->value('public_id');
        self::assertNotSame($fixed['prize_id'], $prize);
        DB::beginTransaction();
        $this->probe($user, 'fixed', ['tier_id' => $tier->public_id, 'prize_id' => $prize]);
        $job = $this->startRoundWorker($user, 'publish-claim', (array) $claim);
        $this->waitOnRow($job);
        DB::commit();
        self::assertTrue($this->resumeRoundWorker($job)['completed']);
        self::assertFalse(app(\App\Domain\Catalog\Services\V2GameWorker::class)->complete($claim));
        self::assertSame('completed', DB::table('game_schedules')->sole()->status);
        self::assertSame(1, DB::table('game_events')->where('action', 'ProbeStale')->count());
        self::assertSame('BET_UNAVAILABLE', $this->spin($user)['code']);
        self::assertSame('BET_UNAVAILABLE', $this->callGame($user, 'status')['code']);
        self::assertSame('refused', DB::table('game_spin_keys')->sole()->state);
        foreach (['game_rounds', 'draw_requests', 'draw_results', 'game_fixed_wins', 'user_prizes'] as $table) {
            self::assertSame(0, DB::table($table)->count(), $table);
        }
        self::assertSame(60000, (int) DB::table('point_ledger_entries')->sum('amount_delta'));

        // An authorized, uncommitted common setting update must never be restored by clear.
        $this->revision = $this->detail()['revision'];
        $this->probe($user, 'shipping_minimum');
        $settings = app(\App\Domain\PrizeShipping\Services\V2ShippingMinimumPointService::class);
        $revision = $settings->policy()['revision'];
        DB::beginTransaction();
        $settings->update($this->context, (string) Str::uuid7(), ['minimum_points' => '700', 'expected_revision' => $revision]);
        $clear = $this->startRoundWorker($user, 'probe', $params + ['mode' => 'clear', 'expected_revision' => $this->revision]);
        self::assertSame($this->revision + 1, $this->resumeRoundWorker($clear)['revision']);
        DB::commit();
        self::assertSame('700', $settings->policy()['minimum_points']);
        self::assertSame($revision + 1, $settings->policy()['revision']);
        self::assertSame(0, DB::table('game_probes')->where('active', true)->count());
    }
}
