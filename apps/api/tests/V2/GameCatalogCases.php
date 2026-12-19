<?php

namespace Tests\V2;

use App\Domain\Catalog\Services\V2GameCsv;
use App\Domain\Catalog\Services\V2GameRead;
use App\Domain\Catalog\Services\V2GameWorker;
use Carbon\CarbonImmutable;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Str;

trait GameCatalogCases
{
    use \Tests\Support\MemberRankAccountingFixture;

    private function stockCsv(string $tier, string $value, int $score = 100, bool $commit = true): array
    {
        $file = $this->file("管理ID,交換ポイント,確率,原価,在庫参考値,グレード\n CARD-001 ,{$score},100,777,{$value},PSA10");
        $plan = $this->send($this->url.$tier.'/preview', ['expected_revision' => $this->revision] + $file)->assertOk()->json();
        if ($commit) {
            self::assertSame([], $plan['errors']);
            $this->mutate($tier.'/import', $file + ['plan_checksum' => $plan['plan_checksum']]);
        }

        return $plan;
    }

    private function changeRef(string $action, ?int $value, ?int $expected, int $status = 200): void
    {
        $this->mutate('/references', ['external_id' => 'CARD-001', 'expected_remaining' => $expected]
            + compact('action', 'value'), $status);
    }

    private function referencePlan(string $action, ?int $value = null): array
    {
        return ['references' => [['external_id' => 'CARD-001'] + compact('action', 'value')]];
    }

    private function book(string $action, ?int $value = null): void
    {
        $this->act('schedule', 200, ['scheduled_at' => now()->addHour()->toISOString()] + $this->referencePlan($action, $value));
        $detail = $this->detail();
        self::assertNotNull($detail['scheduled_at']);
        self::assertSame($action, $detail['references'][0]['pending_action']);
    }

    private function executeBooking(bool $fail = false): void
    {
        $worker = app(V2GameWorker::class);
        $claim = $this->due();
        self::assertTrue($worker->complete($claim, $fail));
        self::assertFalse($worker->complete($claim));
        $this->revision = $this->detail()['revision'];
    }

    private function stockIs(?int $amount, string $state = 'active'): void
    {
        $row = $this->detail()['references'][0];
        self::assertSame($state, $row['status']);
        self::assertSame($amount, $row['remaining']);
        self::assertSame(max(0, -($amount ?? 0)), $row['overdraw']);
    }

    public function test_catalog_stock_csv_and_shared_overdraw(): void
    {
        $a = $this->add(1000);
        $b = $this->add(2000);
        foreach (['-1', '3.4', 'a', '2147483648', '1e1'] as $bad) {
            $plan = $this->stockCsv($a, $bad, commit: false);
            self::assertStringContainsString('2行目 在庫参考値', $plan['errors'][0]);
        }
        $duplicate = $this->file("管理ID,交換ポイント,確率,原価,在庫参考値,在庫参考値\nCARD-001,100,100,1,0,0");
        $errors = $this->send($this->url.$a.'/preview', ['expected_revision' => $this->revision] + $duplicate)
            ->assertOk()->json('errors');
        self::assertNotEmpty($errors);
        self::assertSame(0, DB::table('game_sets')->count());
        self::assertSame(0, $this->stockCsv($a, '0')['rows'][0]['reference_stock']);
        self::assertNotEmpty($this->stockCsv($b, '1')['warnings']);
        $this->act('publish', 409);
        self::assertNull($this->stockCsv($b, '')['rows'][0]['reference_stock']);
        $this->act('publish');
        $user = $this->member();
        $this->stockIs(0);
        $this->getJson(self::ROOT)->assertOk()->assertJsonPath('parents.0.stock_warnings.0.remaining', 0);
        self::assertSame('spin_result', $this->spin($user, 'shared-00', 2000)['outcome']);
        $this->stockIs(-1);
        $this->changeRef('set', 1, -1);
        $before = DB::table('prize_inventories')->orderBy('id')->get();
        $spin = $this->spin($user);
        $this->stockIs(0);
        $this->spin($user, 'shared-01');
        $this->stockIs(-1);
        self::assertSame($spin['roundId'], $this->spin($user)['roundId']);
        $this->checkEnd($user, $spin);
        $this->cardAction($user, $spin);
        $this->stockIs(-1);
        self::assertEquals($before, DB::table('prize_inventories')->orderBy('id')->get());
        $this->getJson(self::ROOT)->assertOk()->assertJsonPath('parents.0.stock_warnings.0.overdraw', 1);
        $this->changeRef('add', 5, 0, 409);
        $this->changeRef('add', 5, -1);
        $this->stockIs(4);
        $this->changeRef('set', 0, 4);
        $this->act('publish', 200, $this->referencePlan('clear'));
        $this->stockIs(null, 'cleared');
        $this->spin($user, 'shared-02');
        $this->stockIs(null, 'cleared');
        $this->getJson(self::ROOT)->assertOk()->assertJsonPath('parents.0.stock_warnings', []);
    }

    public function test_catalog_reference_priority_and_once_only(): void
    {
        $tier = $this->add(1000);
        $this->stockCsv($tier, '');
        $this->act('publish');
        $user = $this->member();
        $this->stockIs(null, 'never');
        $this->changeRef('set', 3, null, 422);
        $this->stockCsv($tier, '30');
        $this->act('publish');
        $this->stockIs(30);
        $this->changeRef('set', 10, 30);
        $this->book('reset');
        $this->stockIs(10);
        $this->changeRef('clear', null, 10);
        $this->executeBooking();
        $this->stockIs(null, 'cleared');
        self::assertStringContainsString('skipped_cleared', DB::table('game_events')->where('action', 'reference_apply')
            ->orderByDesc('id')->value('detail'));
        $this->act('reset');
        $this->act('publish');
        $this->stockIs(null, 'cleared');
        $build = $this->build('switch.1');
        $this->confirmBuild($build);
        $this->act('switch', 200, ['build_id' => $build]);
        $this->stockIs(null, 'cleared');
        $this->act('reset');
        $this->confirmBuild($build);
        $this->book('restart', 12);
        $this->changeRef('set', 11, null, 422);
        $this->executeBooking();
        $this->stockIs(12);
        $this->act('reset');
        $this->changeRef('set', 10, 12);
        $this->reserve();
        $this->changeRef('set', 8, 10);
        $this->spin($user);
        $this->executeBooking();
        $this->stockIs(7);
        $this->act('reset');
        $this->book('reset');
        $this->changeRef('set', 6, 7);
        $this->spin($user, 'stock-02');
        $this->stockIs(5);
        $this->executeBooking();
        $this->stockIs(30);
        $this->act('reset');
        $this->stockCsv($tier, '');
        $this->act('publish');
        $this->stockIs(30);
        $this->book('clear');
        $this->changeRef('set', 9, 30);
        $this->executeBooking();
        $this->stockIs(null, 'cleared');
        $this->act('reset');
        $this->book('restart', 11);
        $this->changeRef('restart', 1, null);
        $this->changeRef('set', 5, 1);
        $this->executeBooking();
        $this->stockIs(11);
        $this->act('reset');
        $this->stockCsv($tier, '50');
        $count = DB::table('game_reference_applications')->count();
        $this->book('reset');
        $this->act('cancel');
        $this->book('reset');
        $this->executeBooking(true);
        $this->stockIs(11);
        self::assertSame($count, DB::table('game_reference_applications')->count());
        self::assertSame($count, DB::table('game_events')->where('action', 'reference_apply')->count());
    }

    public function test_catalog_actual_and_fixed_rollback(): void
    {
        $tier = $this->add(1000);
        $this->stockCsv($tier, '1');
        $this->act('publish');
        $user = $this->member();
        $this->probe($user, 'fail_debit');
        self::assertSame('RESULT_PENDING', $this->spin($user)['code']);
        $this->stockIs(1);
        self::assertSame(0, DB::table('game_daily_returns')->count());
        $this->probe($user, 'clear');
        $prize = DB::table('catalog_prizes')->where('external_id', 'CARD-001')->value('public_id');
        $this->probe($user, 'fixed', ['tier_id' => basename($tier), 'prize_id' => $prize, 'seed' => 42]);
        self::assertSame('spin_result', $this->spin($user)['outcome']);
        self::assertSame(0, DB::table('game_daily_returns')->count());
        $this->stockIs(0);
        $this->probe($user, 'clear');
        $this->spin($user, 'normal-01');
        $this->stockIs(-1);
        $this->artisan('v2:game-gachas:rebuild-returns')->assertSuccessful();
        $this->artisan('v2:game-gachas:rebuild-returns')->assertSuccessful();
        self::assertSame(1, DB::table('game_daily_returns')->value('rounds'));
        self::assertSame('100', DB::table('game_daily_returns')->value('points'));
        $id = basename($this->url);
        self::assertNull($this->detail()['current_tiers'][0]['actual_return']['percent']);
        $day = CarbonImmutable::parse(DB::scalar('select clock_timestamp()'))->setTimezone('Asia/Tokyo')->startOfDay();
        self::assertSame('10.0', V2GameRead::returns($id, $day->addDays(7))[1000]['displayPercent']);
        self::assertArrayNotHasKey(1000, V2GameRead::returns($id, $day->addDays(8)));
        foreach ([[-8, 100, 1, 900], [-7, 100, 1, 0], [-1, 100, 1, 150], [0, 100, 1, 900],
            [-1, 200, 1, 0], [-1, 300, 1, 100], [-1, 400, 2, 1]] as [$offset, $bet, $n, $points]) {
            DB::table('game_daily_returns')->insert(['parent_id' => $id, 'business_day' => $day->addDays($offset)->toDateString(),
                'bet' => $bet, 'rounds' => $n, 'points' => $points]);
        }
        $rates = V2GameRead::returns($id, $day);
        self::assertSame(['2', '200', '150', '75.0'], [$rates[100]['count'], $rates[100]['consumedCoin'],
            $rates[100]['exchangePoints'], $rates[100]['displayPercent']]);
        self::assertSame('0.0', $rates[200]['displayPercent']);
        self::assertSame('33.333333333333333333', $rates[300]['percent']);
        self::assertSame('33.3', $rates[300]['displayPercent']);
        self::assertSame('0.1', $rates[400]['displayPercent']);
        self::assertSame('75.0', $rates[100]['displayPercent']);
    }

    private function anonymous(): string
    {
        return '/api/v2/game-gachas/'.basename($this->url);
    }

    private function lineupUrl(string $revision, int $bet = 1000): string
    {
        return $this->anonymous().'/lineups?betCoin='.$bet.'&publicationRevisionId='.$revision;
    }

    private function editCandidate(string $path, array $extra, int $status = 200): void
    {
        $this->mutate($path, $extra + ['sort_order' => 1, 'available' => true], $status, 'PUT');
    }

    public function test_catalog_public_state_and_lineup_visibility(): void
    {
        $path = $this->add(1000);
        $this->save($path, 100);
        $this->mutate('', ['how_to_play' => '<b>x</b>'] + $this->settings, 422, 'PUT');
        $this->mutate('', ['how_to_play' => 'A', 'important_notes' => 'B'] + $this->settings, 200, 'PUT');
        $url = $this->anonymous();
        $this->getJson($url)->assertNotFound();
        $this->getJson('/api/v2/game-gachas/'.Str::uuid())->assertNotFound();
        $this->reserve();
        $revision = $this->detail()['next_id'];
        $this->getJson($url)->assertNotFound()->assertJsonMissing(['title' => 'Test']);
        $this->getJson($this->lineupUrl($revision))->assertNotFound();
        $this->getJson('/api/v2/game-gachas')->assertOk()->assertJsonCount(0, 'items');
        $this->act('cancel');
        $this->getJson($url)->assertNotFound();
        $this->reserve();
        $this->executeBooking(true);
        $this->getJson($url)->assertNotFound();
        $this->act('publish');
        $user = $this->member();
        $current = $this->getJson($url)->assertOk()->assertJsonPath('howToPlay', 'A')->assertJsonPath('importantNotes', 'B')
            ->assertJsonPath('publicState', 'selling')->assertJsonPath('bets.0.available', true)->json();
        $id = $current['publicationRevisionId'];
        self::assertSame($current['stateVersion'], $this->callGame($user, 'session')['stateVersion']);
        self::assertSame($this->detail()['current_tiers'][0]['actual_return'], $current['bets'][0]['actualReturn']);
        foreach (['playerKey', 'balance', 'seed', 'cost_price', 'probability', 'remaining', 'gameVersion', 'external_id'] as $key) {
            self::assertStringNotContainsString($key, json_encode($current));
        }
        $this->getJson($this->lineupUrl($id))->assertOk()->assertJsonPath('prizes.0.name', 'Library name')
            ->assertJsonPath('prizes.0.gradeLabel', 'PSA10')->assertJsonPath('prizes.0.exchangePoints', 100)
            ->assertJsonPath('prizes.0.rank', 6)->assertJsonStructure(['prizes' => [['image' => ['id', 'path']]]]);
        $this->getJson($this->lineupUrl($id, 0))->assertStatus(422);
        $this->getJson($this->lineupUrl($id, 2))->assertNotFound();
        $this->getJson($this->lineupUrl((string) Str::uuid()))->assertStatus(409)->assertJsonPath('code', 'GAME_REVISION_CHANGED');
        $this->editCandidate($path, ['show_lineup' => false]);
        $this->reserve();
        $this->editCandidate($path, ['show_lineup' => true, 'hidden_ids' => ['CARD-001']]);
        $this->getJson($this->lineupUrl($id))->assertOk()->assertJsonCount(1, 'prizes');
        $this->getJson($url)->assertOk()->assertExactJson($current);
        $this->executeBooking();
        $hidden = $this->getJson($url)->assertOk()->assertJsonPath('bets.0.showLineup', false)->json('publicationRevisionId');
        $this->getJson($this->lineupUrl($id))->assertStatus(409);
        $this->getJson($this->lineupUrl($hidden))->assertOk()->assertExactJson(['visible' => false]);
        $this->act('reset');
        self::assertFalse($this->detail()['tiers'][0]['show_lineup']);
        $this->editCandidate($path, ['show_lineup' => true, 'hidden_ids' => ['CARD-001']]);
        $this->act('publish');
        $visible = $this->detail()['current_id'];
        $this->getJson($this->lineupUrl($visible))->assertOk()->assertJsonCount(0, 'prizes');
        self::assertSame(100, $this->spin($user)['result']['winCoin']);
        $this->act('pause');
        $paused = $this->getJson($url)->assertOk()->assertJsonPath('publicState', 'paused')->assertJsonPath('bets.0.available', false)->json();
        self::assertGreaterThan($current['stateVersion'], $paused['stateVersion']);
        $this->getJson('/api/v2/game-gachas')->assertJsonPath('items.0.publicState', 'paused');
        $this->act('resume');
        $this->editCandidate($path, ['available' => false]);
        $this->act('publish');
        $this->getJson($url)->assertOk()->assertJsonPath('publicState', 'paused');
        self::assertSame('sale', $this->callGame($user, 'session')['mode']);
        $this->act('end');
        $ended = $this->getJson($url)->assertOk()->assertJsonPath('publicState', 'ended')->json();
        self::assertCount(5, $ended);
        self::assertSame($ended['stateVersion'], $this->callGame($user, 'session')['stateVersion']);
        $this->getJson($this->lineupUrl($ended['publicationRevisionId']))->assertNotFound();
        $this->getJson('/api/v2/game-gachas')->assertJsonCount(0, 'items');
    }

    public function test_catalog_conditions_are_frozen_and_declines_are_final(): void
    {
        $path = $this->add(1000);
        $this->stockCsv($path, '5');
        $this->act('publish');
        $user = $this->member();
        $initial = $this->spin($user);
        $before = $this->detail()['tiers'][0]['version_id'];
        $rank = ['member_rank_mode' => 'only', 'member_rank_level' => 7] + V2GameCsv::DEFAULTS;
        foreach ([$rank + ['purchase_right_unit_amount' => 10], ['member_rank_level' => 8] + $rank,
            ['purchase_count_mode' => 'lt', 'purchase_count_value' => 0] + $rank] as $bad) {
            $this->editCandidate($path, ['conditions' => $bad], 422);
        }
        $this->editCandidate($path, ['conditions' => $rank]);
        self::assertNotSame($before, $this->detail()['tiers'][0]['version_id']);
        $this->stockCsv($path, '5');
        self::assertEquals($rank, $this->detail()['tiers'][0]['conditions']);
        $this->reserve();
        $this->editCandidate($path, ['conditions' => V2GameCsv::DEFAULTS]);
        self::assertSame('spin_result', $this->spin($user, 'old-0001')['outcome']);
        $this->executeBooking();
        $this->act('reset');
        self::assertEquals($rank, $this->detail()['tiers'][0]['conditions']);
        self::assertTrue($this->callGame($user, 'session')['bets'][0]['available']);
        self::assertSame('NOT_ELIGIBLE', $this->spin($user, 'rank-0001')['code']);
        $this->act('pause');
        self::assertSame('BET_UNAVAILABLE', $this->spin($user, 'pause-001')['code']);
        $this->act('resume');
        self::assertSame($initial['roundId'], $this->spin($user)['roundId']);
        $this->checkEnd($user, $initial);
        self::assertSame('converted', $this->cardAction($user, $initial)['prizeStatus']);
        DB::table('users')->where('id', $user->id)->update(['created_at' => now()->subDays(5)]);
        foreach ([['audience_code' => 'first_time_users', 'first_time_eligible_days' => 1],
            ['audience_code' => 'line_users'], ['purchase_count_mode' => 'gte', 'purchase_count_value' => 1],
            ['purchase_amount_mode' => 'gte', 'purchase_amount_value' => 1]] as $i => $conditions) {
            $this->editCandidate($path, ['conditions' => $conditions + V2GameCsv::DEFAULTS]);
            $this->act('publish');
            self::assertSame('NOT_ELIGIBLE', $this->spin($user, 'denied-0'.$i)['code']);
        }
        $this->stockIs(3);
        self::assertSame(2, DB::table('game_rounds')->count());
        self::assertSame(2, DB::table('user_prizes')->count());
        $this->editCandidate($path, ['conditions' => ['purchase_amount_mode' => 'eq', 'purchase_amount_value' => 0,
            'purchase_count_mode' => 'lt', 'purchase_count_value' => 1] + V2GameCsv::DEFAULTS]);
        $this->act('publish');
        self::assertSame('NOT_ELIGIBLE', $this->spin($user, 'rank-0001')['code']);
        self::assertSame('spin_result', $this->spin($user, 'allowed-01')['outcome']);
        $request = DB::table('draw_requests')->orderByDesc('id')->first();
        self::assertSame(0, (int) $request->purchase_count_snapshot);
        self::assertNotNull($request->purchase_amount_snapshot);
        self::assertNull($request->purchase_right_amount_snapshot);
        self::assertSame(0, DB::table('member_rank_month_totals')->count());
        $this->stockIs(2);
    }


    public function test_committed_catalog_contention(): void
    {
        $user = $this->raceFixture();
        $parent = basename($this->url);
        $path = '/tiers/'.DB::table('catalog_gachas')->where('game_parent_id', $parent)->orderBy('id')->value('public_id');
        $this->stockCsv($path, '10');
        $this->act('publish');
        $this->stockIs(10);
        $plan = $this->referencePlan('reset');
        $spin = ['spinRequestId' => 'racing-01', 'betCoin' => 1000];
        $book = function () use ($plan) {
            $at = CarbonImmutable::parse(DB::scalar('select clock_timestamp()'))->addHour()->toISOString();
            $this->act('schedule', 200, ['scheduled_at' => $at] + $plan);

            return $this->due();
        };
        $this->stockCsv($path, '30');
        $claim = $book();
        DB::beginTransaction();
        $this->changeRef('set', 7, 10);
        $first = $this->startRoundWorker($user, 'spin', $spin);
        $this->waitOnRow($first);
        DB::commit();
        self::assertSame('spin_result', $this->resumeRoundWorker($first)['outcome']);
        $this->stockIs(6);
        DB::beginTransaction();
        $this->spin($user, 'racing-02');
        $job = $this->startRoundWorker($user, 'publish-claim', (array) $claim);
        $this->waitOnRow($job);
        DB::commit();
        self::assertTrue($this->resumeRoundWorker($job)['completed']);
        $this->revision = $this->detail()['revision'];
        $this->stockIs(30);
        $this->act('reset');
        $this->stockCsv($path, '12');
        $claim = $book();
        DB::beginTransaction();
        self::assertTrue(app(V2GameWorker::class)->complete($claim));
        $last = $this->startRoundWorker($user, 'spin', ['spinRequestId' => 'racing-03'] + $spin);
        $this->waitOnRow($last);
        DB::commit();
        self::assertSame('spin_result', $this->resumeRoundWorker($last)['outcome']);
        $this->stockIs(11);
        $this->revision = $this->detail()['revision'];
        DB::beginTransaction();
        $this->spin($user, 'racing-04');
        $edit = $this->startRoundWorker($user, 'reference', ['admin' => $this->context->adminId, 'external_id' => 'CARD-001',
            'action' => 'set', 'expected_revision' => $this->revision, 'expected_remaining' => 11, 'value' => 999]);
        $this->waitOnRow($edit);
        DB::commit();
        self::assertSame('GAME_CONFLICT', $this->resumeRoundWorker($edit)['code']);
        $this->stockIs(10);
        DB::beginTransaction();
        $this->spin($user, 'racing-05');
        $rebuild = $this->startRoundWorker($user, 'rebuild', []);
        $this->waitOnRow($rebuild);
        DB::commit();
        self::assertTrue($this->resumeRoundWorker($rebuild)['done']);
        self::assertSame(5, DB::table('game_daily_returns')->value('rounds'));
        DB::beginTransaction();
        DB::statement('SELECT game_rebuild_returns(?)', [$parent]);
        $after = $this->startRoundWorker($user, 'spin', ['spinRequestId' => 'racing-06'] + $spin);
        $this->waitOnRow($after);
        DB::commit();
        self::assertSame('spin_result', $this->resumeRoundWorker($after)['outcome']);
        self::assertSame(6, DB::table('game_daily_returns')->value('rounds'));
        $this->stockIs(8);
        $this->act('reset');
        $claim = $book();
        $prior = $this->detail()['current_id'];
        DB::beginTransaction();
        DB::table('game_references')->where('parent_id', $parent)->lockForUpdate()->get();
        $stale = $this->startRoundWorker($user, 'publish-claim', (array) $claim);
        $this->waitOnRow($stale);
        $this->elapse('61 seconds');
        DB::commit();
        self::assertSame(\RuntimeException::class, $this->resumeRoundWorker($stale)['failure']);
        self::assertSame($prior, $this->detail()['current_id']);
        $this->stockIs(8);
        $this->executeBooking();
        $this->stockIs(12);

        // Serialize the first row for a new key with two existing keys under the parent.
        $this->act('reset');
        $service = app(\App\Domain\ContentContact\Services\V2ContentContactAdminService::class);
        $image = $service->uploadBannerAsset($this->context, $this->image(), (string) Str::uuid7());
        $service->createManagedBanner($this->context, ['external_id' => 'NEW', 'asset_id' => $image['id']]
            + $this->bannerInput, (string) Str::uuid7());
        $new = $this->add(3000);
        $file = $this->file("管理ID,交換ポイント,確率,原価,在庫参考値\nNEW,100,100,1,2");
        $preview = $this->send($this->url.$new.'/preview', ['expected_revision' => $this->revision] + $file)->assertOk()->json();
        $this->mutate($new.'/import', $file + ['plan_checksum' => $preview['plan_checksum']]);
        $at = CarbonImmutable::parse(DB::scalar('select clock_timestamp()'))->addHour()->toISOString();
        $this->act('schedule', 200, ['scheduled_at' => $at]);
        $claim = $this->due();
        self::assertFalse(DB::table('game_references')->where('external_id', 'NEW')->exists());
        DB::beginTransaction();
        self::assertTrue(app(V2GameWorker::class)->complete($claim));
        $win = $this->startRoundWorker($user, 'spin', ['spinRequestId' => 'racing-07', 'betCoin' => 3000]);
        $this->waitOnRow($win);
        DB::commit();
        self::assertSame('spin_result', $this->resumeRoundWorker($win)['outcome']);
        self::assertSame(['CARD-001' => 12, 'NEW' => 1, 'OTHER' => null],
            DB::table('game_references')->orderBy('external_id')->pluck('remaining', 'external_id')->all());
        $this->editClockBoundary($user);
    }

    private function editClockBoundary($user): void
    {
        $parent = basename($this->url);
        $at = CarbonImmutable::parse(DB::scalar('select clock_timestamp()'));
        DB::table('game_parents')->where('id', $parent)->update(['publish_end_at' => $at->addSecond()->toISOString()]);
        $before = $this->callGame($user, 'session')['stateVersion'];
        $this->elapse('2 seconds');
        DB::beginTransaction();
        DB::table('game_parents')->where('id', $parent)->lockForUpdate()->first();
        $guest = $this->startRoundWorker($user, 'catalog', []);
        $this->waitOnRow($guest);
        $signed = $this->startRoundWorker($user, 'session', []);
        $this->waitOnRow($signed);
        DB::commit();
        $detail = $this->resumeRoundWorker($guest);
        $session = $this->resumeRoundWorker($signed);
        self::assertSame('ended', $detail['publicState']);
        self::assertSame('recovery', $session['mode']);
        self::assertSame($before + 1, $detail['stateVersion']);
        self::assertSame($detail['stateVersion'], $session['stateVersion']);
        self::assertSame($detail, app(V2GameRead::class)->published($parent, null));
    }


    public function test_catalog_permanent_history_and_display(): void
    {
        $path = $this->add(1000);
        $this->stockCsv($path, '1');
        $this->act('publish');
        $user = $this->member();
        $other = $this->member();
        $spin = $this->spin($user);
        $next = $this->spin($user, 'wire-002');
        $this->spin($other, 'other-001');
        $this->checkEnd($user, $spin);
        $this->cardAction($user, $spin);
        $this->probe($user, 'expire', ['round_id' => $spin['roundId']]);
        $this->artisan('v2:game-gachas:purge')->assertSuccessful();
        self::assertFalse(DB::table('game_recovery')->where('round_id', $spin['roundId'])->exists());
        $this->stockIs(-2);
        $id = $this->detail()['current_id'];
        $state = $this->getJson($this->anonymous())->assertOk()->json('stateVersion');
        DB::table('catalog_gacha_version_prize_display')->update(['display_name' => 'New', 'grade_label' => 'B', 'revision' => 2]);
        $this->getJson($this->lineupUrl($id))->assertOk()->assertJsonPath('prizes.0.name', 'New')->assertJsonPath('prizes.0.gradeLabel', 'B');
        $this->getJson($this->anonymous())->assertOk()->assertJsonPath('stateVersion', $state);
        $this->userHttp(null);
        $url = '/api/v2/me/game-draws';
        $this->getJson($url)->assertUnauthorized();
        $this->userHttp($user);
        $first = $this->getJson($url.'?limit=1')->assertOk()->assertJsonPath('items.0.roundId', $next['roundId'])->json();
        $last = $this->getJson($url.'?limit=1&cursor='.$first['nextCursor'])->assertOk()->assertJsonPath('nextCursor', null)->json('items.0');
        self::assertSame(['type' => 'game', 'roundId' => $spin['roundId'], 'title' => 'Test', 'betCoin' => 1000,
            'occurredAt' => $last['occurredAt'], 'name' => 'New', 'gradeLabel' => 'PSA10', 'exchangePoints' => 100], $last);
        $request = DB::table('draw_requests')->where('user_id', $user->id)->value('public_id');
        $this->getJson('/api/v2/draw-requests/'.$request)->assertNotFound();
        $this->userHttp($other);
        $this->getJson($url)->assertOk()->assertJsonCount(1, 'items')->assertJsonMissing(['roundId' => $spin['roundId']]);
        $this->getJson($url.'?cursor='.$first['nextCursor'])->assertStatus(422);
    }

    public function test_catalog_category_cursor_and_parent_scope(): void
    {
        $category = DB::table('catalog_categories')->where('is_visible', true)->firstOrFail();
        $tag = DB::table('catalog_tags')->where('is_visible', true)->firstOrFail();
        $settings = ['category_id' => $category->public_id, 'tag_ids' => [$tag->public_id], 'sort_order' => 7] + $this->settings;
        $this->mutate('', $settings, 200, 'PUT');
        $list = '/api/v2/game-gachas?limit=1&category='.$category->slug;
        $ids = [];
        $user = $this->member();
        for ($i = 0; $i < 3; $i++) {
            if ($i) {
                $this->url = self::ROOT.'/'.$this->send(self::ROOT, ($i === 2 ? $this->settings : $settings))->assertOk()->json('data.id');
                $this->revision = 1;
            }
            $ids[] = basename($this->url);
            $this->stockCsv($this->add(1000), (string) ($i + 1));
            $this->save($this->add(2000), 100);
            $this->act('publish');
            $this->spin($user);
            $this->stockIs($i);
        }
        $this->getJson('/api/v2/game-gachas')->assertOk()->assertJsonCount(3, 'items')->assertJsonPath('items.0.id', $ids[2]);
        $first = $this->getJson($list)->assertOk()->assertJsonCount(1, 'items')->assertJsonPath('items.0.minBetCoin', 1000)
            ->assertJsonPath('items.0.maxBetCoin', 2000)->assertJsonPath('items.0.sortOrder', 7)
            ->assertJsonPath('items.0.tags.0.id', $tag->public_id)->assertJsonPath('items.0.category.slug', $category->slug)->json();
        $last = $this->getJson($list.'&cursor='.$first['nextCursor'])->assertOk()->assertJsonPath('nextCursor', null)->json('items.0');
        self::assertNotSame($first['items'][0]['id'], $last['id']);
        self::assertSame(3, DB::table('game_daily_returns')->where('rounds', 1)->count());
        $this->getJson($list.'&cursor='.$ids[2])->assertStatus(422);
        $this->getJson('/api/v2/game-gachas?limit=101')->assertStatus(422);
        $this->getJson('/api/v2/game-gachas?category=other')->assertJsonCount(0, 'items');
    }

    public function test_catalog_rank_purchase_snapshot_and_refund(): void
    {
        $this->enableRankFixture(now()->subDay()->toISOString());
        $user = $this->member();
        $this->seedRankState($user, 3);
        $path = $this->add(100);
        $this->editCandidate($path, ['conditions' => ['member_rank_mode' => 'at_least', 'member_rank_level' => 3,
            'purchase_count_mode' => 'eq', 'purchase_count_value' => 1, 'purchase_amount_mode' => 'gte',
            'purchase_amount_value' => 500, 'audience_code' => 'first_time_users'] + V2GameCsv::DEFAULTS]);
        $this->stockCsv($path, '200');
        $this->act('publish');
        self::assertSame('NOT_ELIGIBLE', $this->spin($user, 'prior-001', 100)['code']);
        $payment = $this->settleRankPayment($user, 500);
        $before = DB::table('member_rank_month_totals')->get();
        $won = $this->spin($user, 'after-001', 100);
        self::assertSame('spin_result', $won['outcome']);
        self::assertEquals($before, DB::table('member_rank_month_totals')->get());
        $draw = DB::table('draw_requests')->sole();
        self::assertSame([3, 1, 500], [(int) $draw->member_rank_level, (int) $draw->purchase_count_snapshot,
            (int) $draw->purchase_amount_snapshot]);
        $service = app(\App\Domain\Payment\V2\Services\V2AdminPaymentAdjustmentService::class);
        $admin = $this->rankAdmin();
        $prepared = $service->write($admin, $payment->public_id, 'refund', ['reason' => 'Synthetic refund'], (string) Str::uuid7());
        $service->write($admin, $payment->public_id, 'complete', ['reason' => 'Synthetic refund', 'provider_refund_confirmed' => true],
            (string) Str::uuid7(), $prepared['data']['id']);
        self::assertSame('NOT_ELIGIBLE', $this->spin($user, 'refund-01', 100)['code']);
        self::assertSame($won['roundId'], $this->spin($user, 'after-001', 100)['roundId']);
        $this->stockIs(199);
        foreach ([['catalog_gacha_versions', ['audience_code' => 'all_users']], ['catalog_gacha_versions', ['daily_draw_limit' => 1]],
            ['catalog_gacha_versions', ['purchase_right_unit_amount' => 1]], ['draw_requests', ['purchase_amount_snapshot' => 0]],
            ['game_details', ['show_lineup' => false]], ['game_releases', ['reference_plan' => '[]']]] as [$table, $changes]) {
            try {
                DB::transaction(fn () => DB::table($table)->where('id', $table === 'catalog_gacha_versions'
                    ? $draw->gacha_version_id : DB::table($table)->value('id'))->update($changes));
                self::fail('Unprotected '.$table);
            } catch (\Illuminate\Database\QueryException $e) {
                self::assertContains($e->getCode(), ['P0001', '23514']);
            }
        }
    }


    public function test_catalog_real_round_midnights_and_revisions(): void
    {
        $path = $this->add(100);
        $this->stockCsv($path, '2', 0);
        $this->act('publish');
        $user = $this->member();
        DB::unprepared("CREATE SCHEMA round_fixture;
            CREATE TABLE round_fixture.moment(t timestamptz NOT NULL);
            INSERT INTO round_fixture.moment VALUES(date_trunc('day',clock_timestamp(),'Asia/Tokyo')+interval '24 hours'-interval '1 microsecond');
            CREATE FUNCTION round_fixture.clock_timestamp() RETURNS timestamptz LANGUAGE sql VOLATILE
                AS 'SELECT t FROM round_fixture.moment';
            SET LOCAL search_path=round_fixture,pg_catalog,public");
        $end = CarbonImmutable::parse(DB::scalar('SELECT clock_timestamp()'))->setTimezone('Asia/Tokyo')->startOfDay()->addDays(8);
        $read = fn () => V2GameRead::returns(basename($this->url), $end);
        foreach (['start-01', 'start-02'] as $index => $request) {
            if ($index) {
                $this->elapse('1 microsecond');
            }
            self::assertSame('spin_result', $this->spin($user, $request, 100)['outcome']);
        }
        self::assertSame('0.0', $read()[100]['displayPercent']);
        $this->stockCsv($path, '', 150);
        $this->act('publish');
        $this->elapse('7 days -1 microsecond');
        self::assertSame('spin_result', $this->spin($user, 'finish-01', 100)['outcome']);
        $this->elapse('1 microsecond');
        self::assertSame('spin_result', $this->spin($user, 'finish-02', 100)['outcome']);
        $this->stockIs(-2);
        $rate = $read()[100];
        self::assertSame(['2', '200', '150', '75.0'], [$rate['count'], $rate['consumedCoin'], $rate['exchangePoints'], $rate['displayPercent']]);
        self::assertSame($end->toIso8601String(), $rate['endExclusive']);
        self::assertSame($end->subDays(7)->toIso8601String(), $rate['startAt']);
        $this->getJson($this->anonymous())->assertOk()->assertJsonPath('bets.0.actualReturn', $rate);
        $this->artisan('v2:game-gachas:rebuild-returns')->assertSuccessful();
        self::assertSame($rate, $this->detail()['current_tiers'][0]['actual_return']);
    }

    public function test_catalog_reappearance_card_order_and_authorization(): void
    {
        $a = $this->add(1000);
        $b = $this->add(2000);
        $this->stockCsv($a, '2');
        $this->importOther($b);
        $this->act('publish');
        $this->spin($this->member());
        $this->mutate($a.'/remove', []);
        $this->act('publish');
        $this->stockIs(1);
        $a = $this->add(1000);
        $file = $this->file("管理ID,交換ポイント,確率,原価,表示順,在庫参考値,グレード\nOTHER,100,50,1,1,10,B\nCARD-001,100,50,1,1,12,A");
        $plan = $this->send($this->url.$a.'/preview', ['expected_revision' => $this->revision] + $file)->assertOk()->json();
        $this->mutate($a.'/import', $file + ['plan_checksum' => $plan['plan_checksum']]);
        $this->act('publish');
        $this->stockIs(1);
        $url = $this->lineupUrl($this->detail()['current_id']);
        $prizes = $this->getJson($url)->assertOk()->assertJsonCount(2, 'prizes')->json('prizes');
        self::assertSame(['B', 'A'], array_column($prizes, 'gradeLabel'));
        self::assertSame($prizes, $this->getJson($url)->assertOk()->json('prizes'));
        $this->changeRef('clear', null, 1);
        $this->mutate($a.'/remove', []);
        $this->act('publish');
        $this->stockCsv($this->add(1000), '15');
        $this->act('publish');
        $this->stockIs(null, 'cleared');
        $input = ['external_id' => 'CARD-001', 'expected_remaining' => null, 'action' => 'restart', 'value' => 1,
            'expected_revision' => $this->revision];
        $this->send($this->url.'/references', $input)->assertOk();
        $this->postJson($this->url.'/references', $input)->assertOk()->assertJsonPath('idempotent_replay', true);
        self::assertSame(2, DB::table('game_events')->where('action', 'Reference')->count());
        DB::table('admins')->where('id', $this->context->adminId)->update(['role' => 'operator']);
        $this->send($this->url.'/references', $input)->assertForbidden();
        self::assertSame(2, DB::table('game_events')->where('action', 'Reference')->count());
    }

    public function test_catalog_never_public_and_anonymous_boundary(): void
    {
        $this->save($this->add(1000));
        $this->mutate('', ['publish_end_at' => now()->subHour()->toISOString()] + $this->settings, 200, 'PUT');
        $this->getJson($this->anonymous())->assertNotFound();
        $this->getJson('/api/v2/game-gachas')->assertJsonCount(0, 'items');
        $this->mutate('', $this->settings, 200, 'PUT');
        $this->act('publish');
        $user = $this->member();
        $before = $this->callGame($user, 'session');
        DB::unprepared("CREATE SCHEMA round_fixture;
            CREATE TABLE round_fixture.moment(t timestamptz NOT NULL);
            INSERT INTO round_fixture.moment VALUES(clock_timestamp());
            CREATE FUNCTION round_fixture.clock_timestamp() RETURNS timestamptz LANGUAGE sql VOLATILE
                AS 'SELECT t FROM round_fixture.moment';
            SET LOCAL search_path=round_fixture,pg_catalog,public");
        DB::table('game_parents')->update(['publish_end_at' => DB::raw("clock_timestamp()+interval '1 second'")]);
        $this->elapse('1 second');
        $this->getJson($this->anonymous())->assertOk()->assertJsonPath('publicState', 'ended')
            ->assertJsonPath('stateVersion', $before['stateVersion'] + 1);
        $this->getJson($this->anonymous())->assertOk()->assertJsonPath('stateVersion', $before['stateVersion'] + 1);
        self::assertSame($before['stateVersion'] + 1, $this->callGame($user, 'session')['stateVersion']);
        self::assertSame('BET_UNAVAILABLE', $this->spin($user)['code']);
    }

    public function test_catalog_listing_detects_moved_or_missing_parents(): void
    {
        $category = DB::table('catalog_categories')->where('is_visible', true)->firstOrFail();
        $list = '/api/v2/game-gachas?limit=2&category='.$category->slug;
        $ids = [];
        foreach (['A', 'B', 'C'] as $i => $name) {
            $data = ['category_id' => $category->public_id, 'title' => $name, 'sort_order' => $i + 1] + $this->settings;
            if ($i === 0) {
                $this->mutate('', $data, 200, 'PUT');
            } else {
                $this->url = self::ROOT.'/'.$this->send(self::ROOT, $data)->assertOk()->json('data.id');
                $this->revision = 1;
            }
            $ids[$name] = basename($this->url);
            $this->save($this->add(1000));
            $this->act('publish');
        }
        $page = $this->getJson($list)->assertOk()->json();
        self::assertSame(['A', 'B'], array_column($page['items'], 'title'));
        $next = $list.'&cursor='.$page['nextCursor'];
        $this->getJson($next)->assertOk()->assertJsonCount(1, 'items')->assertJsonPath('items.0.title', 'C')
            ->assertJsonPath('nextCursor', null);
        $cases = [
            ['B', ['sort_order' => 0], ['B', 'A', 'C']],
            ['B', ['sort_order' => 4], ['A', 'C', 'B']],
            ['C', ['sort_order' => 0], ['C', 'A', 'B']],
            ['A', ['sort_order' => 4], ['B', 'C', 'A']],
            ['B', ['ended' => true], ['A', 'C']],
            ['B', ['publish_end_at' => now()->subMinute()], ['A', 'C']],
            ['C', ['category_id' => null], ['A', 'B']],
        ];
        foreach ($cases as [$name, $edit, $expected]) {
            DB::beginTransaction();
            try {
                DB::table('game_parents')->where('id', $ids[$name])->update($edit);
                $expired = $this->getJson($next)->assertStatus(422)->assertJsonPath('code', 'GAME_CURSOR_EXPIRED')
                    ->assertJsonMissingPath('items');
                self::assertStringContainsString('no-store', $expired->headers->get('Cache-Control'));
                $fresh = $this->getJson($list)->assertOk()->json();
                $items = $fresh['items'];
                if ($fresh['nextCursor']) {
                    $last = $this->getJson($list.'&cursor='.$fresh['nextCursor'])->assertOk()->assertJsonPath('nextCursor', null);
                    $items = array_merge($items, $last->json('items'));
                }
                self::assertSame($expected, array_column($items, 'title'));
            } finally {
                DB::rollBack();
            }
        }
        foreach ([$list.'&cursor='.$ids['B'], '/api/v2/game-gachas?cursor='.$page['nextCursor'],
            '/api/v2/game-gachas?category=other&cursor='.$page['nextCursor']] as $url) {
            $this->getJson($url)->assertStatus(422)->assertJsonPath('code', 'GAME_CURSOR_EXPIRED');
        }
        foreach (['bad', 'g1.0.invalid', str_repeat('0', 129)] as $cursor) {
            $this->getJson($list.'&cursor='.$cursor)->assertStatus(422)->assertJsonPath('code', 'INVALID_GAME_INPUT');
        }
    }

    public function test_catalog_preflight_freezes_saved_settings_and_reset_for_each_release_path(): void
    {
        $a = $this->add(1000);
        $b = $this->add(2000);
        $this->stockCsv($a, '1');
        $this->stockCsv($b, '');
        $this->act('publish');
        $user = $this->member();
        $this->stockCsv($a, '30');
        $line = ['audience_code' => 'line_users'] + V2GameCsv::DEFAULTS;
        foreach (['publish', 'schedule'] as $i => $action) {
            if ($i) {
                $this->changeRef('set', 1, 30);
            }
            $this->editCandidate($a, ['show_lineup' => false, 'hidden_ids' => [], 'conditions' => $line]);
            $this->editCandidate($b, ['show_lineup' => true, 'hidden_ids' => ['CARD-001'], 'conditions' => $line]);
            $current = $this->detail()['current_id'];
            $this->send($this->url.'/preflight', ['expected_revision' => $this->revision])->assertOk()
                ->assertJsonPath('issues', [])->assertJsonPath('revision', $this->revision);
            $this->stockIs(1);
            $this->act($action, 200, $this->referencePlan('reset') + ($i ? ['scheduled_at' => now()->addHour()->toISOString()] : []));
            $detail = $this->detail();
            $release = $i ? $detail['next_id'] : $detail['current_id'];
            $plan = DB::table('game_releases')->where('id', $release)->value('reference_plan');
            self::assertEquals([['external_id' => 'CARD-001', 'action' => 'reset', 'value' => 30, 'csv' => 30]], json_decode($plan, true));
            if ($i) {
                self::assertSame($current, $detail['current_id']);
                $this->stockIs(1);
                $this->executeBooking();
            }
            $this->stockIs(30);
            self::assertSame($release, $this->detail()['current_id']);
            $this->getJson($this->lineupUrl($release))->assertOk()->assertExactJson(['visible' => false]);
            $this->getJson($this->lineupUrl($release, 2000))->assertOk()->assertJsonCount(0, 'prizes');
            foreach ([1000, 2000] as $price) {
                self::assertSame('NOT_ELIGIBLE', $this->spin($user, "denied-$i-$price", $price)['code']);
            }
            $session = $this->callGame($user, 'session');
            self::assertSame([true, true], collect($session['bets'])->pluck('available')->all());
            self::assertSame(10000, $session['balanceCoin']);
            self::assertSame(0, DB::table('game_rounds')->count());
            self::assertSame(0, DB::table('user_prizes')->count());
            $this->stockIs(30);
        }
    }

    public function test_catalog_lineup_only_drift_retains_the_tier_version_and_blocks_stale_candidate(): void
    {
        $path = $this->add(1000);
        $this->save($path);
        $this->act('publish');
        $original = $this->detail()['tiers'][0]['version_id'];
        foreach ([false, true] as $visible) {
            $this->editCandidate($path, ['show_lineup' => $visible]);
            $this->reserve();
            $this->editCandidate($path, ['show_lineup' => ! $visible]);
            $this->executeBooking();
            $data = $this->detail();
            $releases = collect($data['releases'])->keyBy('id');
            $three = [$releases[$data['source_id']]['tiers'][0], $releases[$data['current_id']]['tiers'][0], $data['tiers'][0]];
            self::assertSame([! $visible, $visible, ! $visible], array_column($three, 'show_lineup'));
            self::assertSame([$original, $original, $original], array_column($three, 'version_id'));
            $this->act('publish', 409);
            $this->act('reset');
            self::assertSame($visible, $this->detail()['tiers'][0]['show_lineup']);
        }
    }
}
