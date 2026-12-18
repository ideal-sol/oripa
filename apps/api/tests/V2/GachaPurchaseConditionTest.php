<?php

namespace Tests\V2;

use App\Domain\Catalog\Exceptions\V2CatalogException;
use App\Domain\Catalog\Services\V2CatalogReadService;
use App\Domain\Catalog\Services\V2GachaCompositionService;
use App\Domain\Catalog\Services\V2GachaCopyService;
use App\Domain\Catalog\Services\V2GachaPurchaseCondition;
use App\Domain\Catalog\Services\V2GachaPurchaseRight;
use App\Domain\MemberRank\Services\V2MemberRankPaymentOriginPolicy;
use App\Domain\Reporting\Services\V2GachaPurchaseRightReport;
use App\Domain\Reporting\Services\V2ReportingService;
use App\Domain\Draw\Exceptions\V2DrawException;
use App\Domain\Payment\V2\Services\V2AdminPaymentAdjustmentService;
use Carbon\Carbon;
use Carbon\CarbonImmutable;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Auth;
use Illuminate\Database\QueryException;
use App\Domain\Payment\V2\Services\V2PaymentService;
use Illuminate\Support\Str;
use PHPUnit\Framework\Attributes\DataProvider;
use Tests\Support\MemberRankGachaFixture;
use Tests\TestCase;

final class GachaPurchaseConditionTest extends TestCase
{
    use MemberRankGachaFixture;

    protected function setUp(): void
    {
        parent::setUp();
        $this->configureRankFixture();
        DB::beginTransaction();
        $this->importRankGachas();
    }

    protected function tearDown(): void
    {
        while (DB::transactionLevel() > 0) {
            DB::rollBack();
        }
        Carbon::setTestNow();
        CarbonImmutable::setTestNow();
        Auth::forgetGuards();
        parent::tearDown();
    }

    public static function boundaries(): array
    {
        return [
            ['purchase_count', 'eq', 0, 0, true], ['purchase_count', 'eq', 0, 1, false],
            ['purchase_count', 'gte', 3, 2, false], ['purchase_count', 'gte', 3, 3, true],
            ['purchase_count', 'lt', 3, 2, true], ['purchase_count', 'lt', 3, 3, false],
            ['purchase_amount', 'gte', 10000, 9999, false], ['purchase_amount', 'gte', 10000, 10000, true],
            ['purchase_amount', 'eq', 10000, 9999, false], ['purchase_amount', 'eq', 10000, 10000, true],
            ['purchase_amount', 'eq', 10000, 10001, false], ['purchase_amount', 'lt', 10000, 9999, true],
            ['purchase_amount', 'lt', 10000, 10000, false],
        ];
    }

    #[DataProvider('boundaries')]
    public function test_real_payment_boundaries_presentation_and_draw(string $field, string $mode, int $threshold, int $actual, bool $eligible): void
    {
        $user = $this->fundedRankUser(1);
        if ($field === 'purchase_count') {
            for ($count = 0; $count < $actual; $count++) {
                $this->settleRankPayment($user, 100);
            }
        } elseif ($actual > 0) {
            $this->settleRankPayment($user, $actual);
        }
        $gacha = $this->rankGacha(overrides: [$field.'_mode' => $mode, $field.'_value' => $threshold]);
        $state = app(V2CatalogReadService::class)->presentationState($gacha->public_id, $user);
        self::assertSame($eligible, $state['eligible']);
        self::assertSame($actual, $state['purchase_progress'][$field]);
        self::assertSame(['operator' => $mode, 'value' => $threshold], $state['conditions'][$field]);
        if (! $eligible) {
            self::assertSame($field.'_not_eligible', $state['ineligible_reason']);
            try {
                $this->rankDraw($user, $gacha);
                self::fail('An ineligible purchase history must not draw.');
            } catch (V2DrawException $error) {
                self::assertSame('GACHA_'.strtoupper($field).'_NOT_ELIGIBLE', $error->errorCode);
            }
        } else {
            $this->rankDraw($user, $gacha);
            $snapshot = DB::table('draw_requests')->where('user_id', $user->id)->sole();
            self::assertSame($actual, (int) $snapshot->{$field.'_snapshot'});
        }
    }

    public function test_progress_updates_once_per_list_and_unlimited_draws_preserve_idempotency(): void
    {
        $user = $this->fundedRankUser(1);
        $gacha = $this->rankGacha(overrides: ['purchase_count_mode' => 'gte', 'purchase_count_value' => 3,
            'purchase_amount_mode' => 'gte', 'purchase_amount_value' => 10000]);
        $other = $this->rankGacha(overrides: ['purchase_count_mode' => 'eq', 'purchase_count_value' => 2]);
        $this->settleRankPayment($user, 4000);
        $this->settleRankPayment($user, 4000, 1000);
        $catalog = app(V2CatalogReadService::class);
        DB::enableQueryLog();
        DB::flushQueryLog();
        $list = $catalog->list(100, null, null, null, $user);
        $queries = DB::getQueryLog();
        DB::disableQueryLog();
        self::assertCount(1, array_filter($queries, fn (array $query): bool => str_contains($query['query'], 'COUNT(*) AS purchase_count')));
        $state = collect($list['data'])->firstWhere('id', $gacha->public_id)['presentation'];
        self::assertSame(['purchase_count' => 2, 'purchase_amount' => 8000,
            'purchase_count_remaining' => 1, 'purchase_amount_remaining' => 2000], $state['purchase_progress']);
        self::assertTrue(collect($list['data'])->firstWhere('id', $other->public_id)['presentation']['eligible']);
        self::assertNull($catalog->presentationState($gacha->public_id, null)['purchase_progress']);
        $this->settleRankPayment($user, 2000);
        $first = $this->rankDraw($user, $gacha, 'g1-replay');
        $replay = $this->rankDraw($user, $gacha, 'g1-replay');
        self::assertTrue($replay['idempotent_replay']);
        $first['idempotent_replay'] = true;
        self::assertEquals($first, $replay);
        $this->rankDraw($user, $gacha);
        self::assertSame(2, DB::table('draw_requests')->where('user_id', $user->id)->count());
        $state = $catalog->presentationState($gacha->public_id, $user);
        self::assertNull($state['purchase_progress']['purchase_count_remaining']);
        self::assertNull($state['purchase_progress']['purchase_amount_remaining']);
        self::assertSame(3, $state['purchase_progress']['purchase_count']);
        self::assertFalse($catalog->presentationState($other->public_id, $user)['eligible']);
        DB::statement('SET CONSTRAINTS ALL IMMEDIATE');
    }

    public function test_pending_payments_and_pending_refunds_only_successful_adjustments_are_excluded(): void
    {
        $user = $this->fundedRankUser(1);
        $this->rankPayment($user, 500);
        self::assertSame(['purchase_count' => 0, 'purchase_amount' => 0], V2GachaPurchaseCondition::aggregate($user->id));
        $payment = $this->settleRankPayment($user, 1000, 100);
        $context = $this->rankAdmin();
        $adjustments = app(V2AdminPaymentAdjustmentService::class);
        $prepared = $adjustments->write($context, $payment->public_id, 'refund', ['reason' => 'Synthetic G1 refund'], (string) Str::uuid7());
        self::assertSame(['purchase_count' => 1, 'purchase_amount' => 1000], V2GachaPurchaseCondition::aggregate($user->id));
        $adjustments->write($context, $payment->public_id, 'complete',
            ['reason' => 'Synthetic G1 refund success', 'provider_refund_confirmed' => true], (string) Str::uuid7(), $prepared['data']['id']);
        self::assertSame(['purchase_count' => 0, 'purchase_amount' => 0], V2GachaPurchaseCondition::aggregate($user->id));
        $payment = $this->settleRankPayment($user, 2000);
        $adjustments->write($context, $payment->public_id, 'chargeback', ['reason' => 'Synthetic G1 chargeback'], (string) Str::uuid7());
        self::assertSame(['purchase_count' => 0, 'purchase_amount' => 0], V2GachaPurchaseCondition::aggregate($user->id));
        $parent = DB::table('payment_adjustments')->where('payment_id', $payment->id)->where('type', 'chargeback')->sole();
        $payments = app(V2PaymentService::class);
        $event = $payments->recordVerifiedProviderEvent('fincode', 'g1-'.Str::uuid7(), 'payment.chargeback_reversed', '{}', [], $payment->id);
        $payments->recordChargebackReversal($event->id, $parent->id);
        self::assertSame(['purchase_count' => 0, 'purchase_amount' => 0], V2GachaPurchaseCondition::aggregate($user->id));
    }

    public function test_copy_defaults_and_reason_priority(): void
    {
        $user = $this->fundedRankUser(1);
        $conditions = ['purchase_count_mode' => 'gte', 'purchase_count_value' => 3,
            'purchase_amount_mode' => 'gte', 'purchase_amount_value' => 10000];
        $gacha = $this->rankGacha(overrides: $conditions);
        $copy = app(V2GachaCopyService::class)->projection($gacha->public_id, true);
        self::assertSame($conditions, array_intersect_key($copy, $conditions));
        $state = app(V2CatalogReadService::class)->presentationState($gacha->public_id, $user);
        self::assertSame('purchase_count_not_eligible', $state['ineligible_reason']);
        $ranked = $this->rankGacha('standard', 'only', 1, $conditions);
        self::assertSame('member_rank_not_eligible', app(V2CatalogReadService::class)->presentationState($ranked->public_id, $user)['ineligible_reason']);
        $audience = $this->rankGacha('standard', 'only', 1, [...$conditions, 'audience_code' => 'first_time_users']);
        self::assertSame('audience_not_eligible', app(V2CatalogReadService::class)->presentationState($audience->public_id, $user)['ineligible_reason']);
        $fixture = DB::table('catalog_gacha_versions')->where('public_id', '0198a001-0000-7000-8000-000000000012')->first();
        self::assertSame('none', $fixture->purchase_count_mode);
        self::assertNull($fixture->purchase_amount_value);
    }

    public function test_database_guards_preserve_published_conditions_and_draw_snapshots(): void
    {
        $user = $this->fundedRankUser(1);
        $gacha = $this->rankGacha(overrides: ['purchase_count_mode' => 'eq', 'purchase_count_value' => 0]);
        $draw = $this->rankDraw($user, $gacha);
        $this->rejectSql(fn () => DB::table('catalog_gacha_versions')->where('id', $gacha->published_version_id)
            ->update(['purchase_count_mode' => 'none', 'purchase_count_value' => null]));
        foreach ([['purchase_count_snapshot', 1], ['purchase_amount_snapshot', 1], ['purchase_count_snapshot', null]] as [$field, $value]) {
            $this->rejectSql(fn () => DB::table('draw_requests')->where('public_id', $draw['id'])->update([$field => $value]));
        }
        $this->rejectSql(fn () => DB::table('draw_requests')->where('public_id', $draw['id'])->delete());
        $service = app(V2GachaCompositionService::class);
        $draft = $service->save($service->validate($this->rankGachaInput()), null, null, $this->rankAdmin());
        foreach ([
            ['purchase_count_mode' => 'eq'], ['purchase_count_value' => 1],
            ['purchase_count_mode' => 'gte', 'purchase_count_value' => 0],
            ['purchase_amount_mode' => 'lt', 'purchase_amount_value' => 0],
            ['purchase_count_mode' => 'eq', 'purchase_count_value' => 0, 'purchase_amount_mode' => 'gte', 'purchase_amount_value' => 1],
        ] as $invalid) {
            $this->rejectSql(fn () => DB::table('catalog_gacha_versions')->where('gacha_id', $draft->id)->update($invalid));
        }
        DB::statement('SET CONSTRAINTS ALL IMMEDIATE');
    }

    public function test_http_purchase_problem_codes_and_cache_separation(): void
    {
        $user = $this->fundedRankUser(1);
        config(['v2_identity.origins.user' => 'https://storefront.example.test']);
        foreach (['purchase_count', 'purchase_amount'] as $field) {
            $gacha = $this->rankGacha(overrides: [$field.'_mode' => 'gte', $field.'_value' => 1]);
            $this->getJson('/api/v2/gachas/'.$gacha->public_id)->assertOk()
                ->assertJsonPath('data.presentation.conditions.'.$field.'.value', 1)
                ->assertJsonPath('data.presentation.purchase_progress', null);
            Auth::guard('v2_user')->setUser($user);
            $this->getJson('/api/v2/gachas')->assertOk()->assertHeader('Cache-Control', 'no-store, private');
            $csrf = str_repeat('b', 64);
            $this->withCredentials()->withServerVariables(['HTTPS' => 'on'])
                ->withUnencryptedCookie('__Host-oripa_user_xsrf', $csrf)
                ->withHeaders(['Origin' => 'https://storefront.example.test', 'X-XSRF-TOKEN' => $csrf,
                    'Sec-Fetch-Site' => 'same-origin', 'Idempotency-Key' => 'g1-http-'.$field])
                ->postJson('/api/v2/gachas/'.$gacha->public_id.'/draws', ['draw_count' => 1])
                ->assertForbidden()->assertJsonPath('code', 'GACHA_'.strtoupper($field).'_NOT_ELIGIBLE');
        }
    }

    public static function paymentScopes(): array
    {
        return ['commercial' => [true], 'OLD Test' => [false]];
    }

    private function oldTestIdentity(): void
    {
        config(['app.env' => 'local', 'v2_identity.origins.user' => 'https://test.luxe-pack.biz',
            'v2_identity.origins.admin' => 'https://admin-test.luxe-pack.biz']);
    }

    public function test_old_test_rights_use_only_saved_test_payments_and_keep_lifetime_conditions_commercial(): void
    {
        $gacha = $this->rankGacha(overrides: ['purchase_right_unit_amount' => 100, 'allowed_draw_counts' => [1, 5]]);
        $user = $this->fundedRankUser(1);
        $start = CarbonImmutable::parse($gacha->first_published_at);
        $this->rankClock($start->addMinute()->toIso8601String());
        $test = $this->settleRankPayment($user, 500, 250, $start->toIso8601String(), commercial: false);
        self::assertDatabaseHas('payment_commercial_classifications', ['payment_id' => $test->id,
            'classification' => 'test', 'reason' => 'provider_test_mode']);
        $this->rankClock($start->addMinutes(2)->toIso8601String());
        $right = fn () => app(V2CatalogReadService::class)->presentationState($gacha->public_id, $user)['purchase_right'];
        $this->oldTestIdentity();
        self::assertSame('500', $right()['counted_amount']);
        self::assertSame('5', $right()['remaining_count']);
        self::assertSame(['purchase_count' => 0, 'purchase_amount' => 0], V2GachaPurchaseCondition::aggregate($user->id));
        $this->settleRankPayment($user, 200, providerAt: $start->toIso8601String());
        $this->rankPayment($user, 900, commercial: false); // Not yet confirmed.
        $this->settleRankPayment($user, 700, providerAt: $start->subSecond()->toIso8601String(), commercial: false);
        $other = $this->rankUser();
        $this->settleRankPayment($other, 100, providerAt: $start->toIso8601String());
        $this->rankClock($start->addMinutes(3)->toIso8601String());
        $context = $this->rankAdmin();
        $report = app(V2GachaPurchaseRightReport::class);
        $rows = fn () => $report->page($context, $gacha->public_id, [])['data'];
        self::assertSame('500', $right()['counted_amount']);
        self::assertSame([$user->public_id], array_column($rows(), 'user_id'));
        self::assertSame('500', $rows()[0]->counted_amount);
        self::assertSame(['purchase_count' => 1, 'purchase_amount' => 200], V2GachaPurchaseCondition::aggregate($user->id));
        self::assertFalse(app(V2MemberRankPaymentOriginPolicy::class)->eligible($test->id));
        $sales = fn () => app(V2ReportingService::class)->monthlySales($context, $start->setTimezone('Asia/Tokyo')->format('Y-m'))['gross_sales'];
        self::assertSame(['count' => 2, 'amount' => 300], $sales());

        // Even both OLD origins cannot override the production runtime.
        config(['app.env' => 'production', 'v2_fincode.base_url' => 'https://api.test.fincode.jp']);
        self::assertSame('200', $right()['counted_amount']);
        self::assertSame('2', $right()['remaining_count']);
        self::assertCount(2, $rows());
        config(['v2_identity.origins.user' => 'https://shop.example.test', 'v2_identity.origins.admin' => 'https://admin.example.test']);
        self::assertSame('200', $right()['counted_amount']);
        self::assertSame(['count' => 2, 'amount' => 300], $sales());

        foreach (['app.env' => 'unknown', 'v2_identity.origins.user' => null, 'v2_identity.origins.admin' => 'https://admin.example.test'] as $key => $value) {
            $this->oldTestIdentity();
            config([$key => $value]);
            self::assertNull(V2GachaPurchaseRight::paymentClassification());
            self::assertSame('0', $right()['counted_amount']);
            self::assertSame([], $rows());
        }
    }

    public function test_old_test_rejects_missing_inconsistent_legacy_and_excluded_classifications(): void
    {
        $this->oldTestIdentity();
        $gacha = $this->rankGacha(overrides: ['purchase_right_unit_amount' => 100]);
        $start = CarbonImmutable::parse($gacha->first_published_at);
        $this->rankClock($start->addMinute()->toIso8601String());
        $payment = $this->settleRankPayment($this->rankUser(), 500, providerAt: $start->toIso8601String(), commercial: false);
        $rows = app(V2GachaPurchaseRightReport::class)->rows($gacha->public_id, []);
        self::assertSame('500', $rows->sole()->counted_amount);
        // Read-only projections exercise legacy states without mutating protected history.
        foreach ([
            ['test', 'provider_test_mode', false, false],
            ['test', 'provider_live_mode', true, false],
            ['commercial', 'provider_test_mode', true, false],
            ['test', 'pay1_existing_fincode', true, false],
            ['test', 'provider_test_mode', true, true],
        ] as [$classification, $reason, $present, $excluded]) {
            $sql = 'WITH payment_commercial_classifications AS (
                SELECT ?::bigint AS payment_id, ?::text AS classification, ?::text AS reason WHERE ?::boolean
            ), member_rank_prelaunch_excluded_origins AS (SELECT ?::bigint AS payment_id WHERE ?::boolean) ';
            self::assertSame([], DB::select($sql.$rows->toSql(), [
                $payment->id, $classification, $reason, $present, $payment->id, $excluded, ...$rows->getBindings(),
            ]));
        }
    }

    public function test_old_test_rights_follow_each_member_and_publication_and_stop_at_the_cap(): void
    {
        $this->oldTestIdentity();
        $gacha = $this->rankGacha(overrides: ['purchase_right_unit_amount' => 100, 'purchase_right_max_count' => 5,
            'price_points' => 10, 'allowed_draw_counts' => [1, 5]]);
        $options = app(V2GachaCopyService::class)->projection($gacha->public_id, true);
        $copy = $this->rankGacha(overrides: [...$options, 'publish_start_at' => '2026-07-01T00:00:00Z']);
        $user = $this->fundedRankUser(1);
        $start = CarbonImmutable::parse($copy->first_published_at);
        $this->rankClock($start->addMinute()->toIso8601String());
        $state = fn ($item, $member) => app(V2CatalogReadService::class)->presentationState($item->public_id, $member);
        $this->settleRankPayment($user, 500, providerAt: $start->toIso8601String(), commercial: false);
        foreach ([$gacha, $copy] as $item) {
            self::assertSame('500', $state($item, $user)['purchase_right']['counted_amount']);
            self::assertSame([1, 5], $state($item, $user)['allowed_draw_counts']);
        }
        $other = $this->fundedRankUser(1);
        $this->settleRankPayment($other, 300, providerAt: $start->subSecond()->toIso8601String(), commercial: false);
        self::assertSame('0', $state($copy, $other)['purchase_right']['counted_amount']);
        self::assertSame('0', $state($gacha, $other)['purchase_right']['remaining_count']);
        $this->settleRankPayment($other, 150, providerAt: $start->toIso8601String(), commercial: false);
        self::assertSame('50', $state($copy, $other)['purchase_right']['amount_to_next']);

        $wallet = fn () => DB::table('wallets')->where('user_id', $user->id)->sole();
        $before = $wallet();
        self::assertSame(500, (int) $before->paid_balance);
        $this->rankDraw($user, $gacha, 'test-right-replay');
        $this->rankDraw($user, $gacha, 'test-right-replay');
        self::assertSame('4', $state($gacha, $user)['purchase_right']['remaining_count']);
        self::assertSame([1], $state($gacha, $user)['allowed_draw_counts']);
        self::assertSame(10, $before->free_balance - $wallet()->free_balance);
        $this->rankDraw($user, $gacha);
        $three = $wallet();
        try {
            app(\App\Domain\Draw\Services\V2DrawService::class)->create($user, $gacha->public_id, 5, 'test-five-rejected', (string) Str::uuid7());
            self::fail('Five draws spent three rights.');
        } catch (V2DrawException $e) {
            self::assertSame(409, $e->status);
            self::assertSame('GACHA_PURCHASE_RIGHT_INSUFFICIENT', $e->errorCode);
        }
        self::assertEquals($three, $wallet());
        self::assertSame('3', $state($gacha, $user)['purchase_right']['remaining_count']);
        for ($i = 0; $i < 3; $i++) {
            $this->rankDraw($user, $gacha);
        }
        self::assertSame(50, $before->free_balance - $wallet()->free_balance);
        self::assertSame('5', $state($copy, $user)['purchase_right']['remaining_count']);
        $context = $this->rankAdmin();
        $report = app(V2GachaPurchaseRightReport::class);
        // Project the same five completed draws as QA without editing immutable draw history.
        $rows = $report->rows($gacha->public_id, [])->where('user_id', $user->id);
        $qa = DB::selectOne('WITH draw_requests AS (
            SELECT gacha_draw_state_id, user_id, status, executed_count, true AS is_qa_draw FROM draw_requests
        ) '.$rows->toSql(), $rows->getBindings());
        self::assertSame('0', $qa->used_count);
        self::assertSame('5', $qa->remaining_count);
        self::assertSame([$other->public_id], array_column($report->page($context, $gacha->public_id, ['remaining_only' => 'true'])['data'], 'user_id'));
        ob_start();
        $report->export($context, $gacha->public_id, [])->sendContent();
        self::assertStringContainsString($user->public_id.',500,5,5,0', ob_get_clean());
        $this->settleRankPayment($user, 500, providerAt: $start->addSecond()->toIso8601String(), commercial: false);
        $right = $state($gacha, $user)['purchase_right'];
        self::assertSame('1000', $right['counted_amount']);
        self::assertSame('5', $right['earned_count']);
        self::assertSame('0', $right['remaining_count']);
        self::assertNull($right['amount_to_next']);
    }

    #[DataProvider('paymentScopes')]
    public function test_purchase_right_window_counts_actual_payment_and_completed_draws(bool $commercial): void
    {
        if (! $commercial) {
            $this->oldTestIdentity();
        }
        $user = $this->fundedRankUser(1);
        $gacha = $this->rankGacha(overrides: ['purchase_right_unit_amount' => 5000, 'allowed_draw_counts' => [1, 5]]);
        $other = $this->rankGacha(overrides: ['purchase_right_unit_amount' => 5000, 'purchase_right_max_count' => 1]);
        $start = CarbonImmutable::parse($gacha->first_published_at);
        $this->rankClock($start->addSeconds(30)->toIso8601String());
        $catalog = app(V2CatalogReadService::class);
        $state = fn () => $catalog->presentationState($gacha->public_id, $user);
        $this->settleRankPayment($user, 5000, providerAt: $start->subSecond()->toIso8601String(), commercial: $commercial);
        self::assertSame('purchase_right_insufficient', $state()['ineligible_reason']);
        $this->settleRankPayment($user, 7000, 5000, $start->addSecond()->toIso8601String(), commercial: $commercial);
        self::assertSame('7000', $state()['purchase_right']['counted_amount']);
        self::assertSame('3000', $state()['purchase_right']['amount_to_next']);
        self::assertSame([1], $state()['allowed_draw_counts']);
        $this->settleRankPayment($user, 3000, providerAt: $start->addSeconds(2)->toIso8601String(), commercial: $commercial);
        self::assertSame('2', $state()['purchase_right']['earned_count']);
        self::assertNull($catalog->presentationState($other->public_id, $user)['purchase_right']['amount_to_next']);
        $guest = $catalog->getBySlug($gacha->slug)['presentation']['purchase_right'];
        self::assertSame(['unit_amount', 'max_count', 'counting_started_at', 'closed'], array_keys($guest));
        $this->getJson('/api/v2/gachas/'.$gacha->public_id)->assertOk()
            ->assertJsonMissingPath('data.presentation.purchase_right.counted_amount');
        DB::enableQueryLog();
        DB::flushQueryLog();
        $list = $catalog->list(100, null, null, null, $user);
        $aggregateQueries = array_filter(DB::getQueryLog(), fn ($q) => str_contains($q['query'], 'jsonb_to_recordset'));
        DB::disableQueryLog();
        self::assertCount(1, $aggregateQueries);
        self::assertSame('2', collect($list['data'])->firstWhere('id', $gacha->public_id)['presentation']['purchase_right']['remaining_count']);
        $path = '/api/v2/gacha-presentations/'.$gacha->public_id;
        Auth::guard('v2_user')->setUser($user);
        $this->getJson($path)->assertOk()->assertHeader('Cache-Control', 'no-store, private')
            ->assertJsonPath('data.purchase_right.remaining_count', '2');
        Auth::guard('v2_user')->setUser($this->fundedRankUser(1));
        $this->getJson($path)->assertOk()->assertHeader('Cache-Control', 'no-store, private')
            ->assertJsonPath('data.purchase_right.remaining_count', '0');
        $this->rankDraw($user, $gacha, 'right-idempotency-key');
        $this->rankDraw($user, $gacha, 'right-idempotency-key');
        self::assertSame('1', $state()['purchase_right']['remaining_count']);
        $draw = DB::table('draw_requests')->where('user_id', $user->id)->sole();
        self::assertSame('10000', (string) $draw->purchase_right_amount_snapshot);
        self::assertSame('2', (string) $draw->purchase_right_earned_snapshot);
        self::assertSame('0', (string) $draw->purchase_right_used_snapshot);
        $this->rejectSql(fn () => DB::table('draw_requests')->where('id', $draw->id)->update(['purchase_right_used_snapshot' => 1]));
        $report = app(\App\Domain\Reporting\Services\V2GachaPurchaseRightReport::class);
        $context = $this->rankAdmin();
        $row = $report->page($context, $gacha->public_id, ['remaining_only' => 'true'])['data'][0];
        self::assertSame($user->public_id, $row->user_id);
        self::assertSame($state()['purchase_right']['remaining_count'], $row->remaining_count);
        ob_start();
        $report->export($context, $gacha->public_id, [])->sendContent();
        $csv = ob_get_clean();
        self::assertStringContainsString($user->public_id.',10000,2,1,1', $csv);
        foreach (['report.export.started', 'report.export.succeeded'] as $action) {
            self::assertDatabaseHas('audit_logs', ['action_code' => $action, 'request_id' => $context->requestId]);
        }
    }

    #[DataProvider('paymentScopes')]
    public function test_purchase_right_exports_switch_at_10001_rows_and_the_worker_preserves_all_rows(bool $commercial): void
    {
        if (! $commercial) {
            $this->oldTestIdentity();
        }
        $gacha = $this->rankGacha(overrides: ['purchase_right_unit_amount' => 100]);
        $start = CarbonImmutable::parse($gacha->first_published_at);
        $this->rankClock($start->addMinute()->toIso8601String());
        $context = $this->rankAdmin();
        \Illuminate\Support\Facades\Storage::fake('local');
        DB::statement(<<<'SQL'
            WITH buyers AS (
                INSERT INTO users(public_id, email_display, email_normalized, password_hash, state, created_at, updated_at)
                SELECT gen_random_uuid(), 'charge-' || n || '@example.test', 'charge-' || n || '@example.test',
                    ?, 'active', now(), now() FROM generate_series(1, 10001) n
                RETURNING id, email_normalized
            ), purchases AS (
                INSERT INTO payments(public_id, user_id, provider_code, provider_payment_id, status, amount, currency,
                    paid_point_amount, free_point_amount, plan_name_snapshot, plan_code_snapshot, succeeded_at,
                    points_granted_at, metadata, created_at, updated_at)
                SELECT gen_random_uuid(), id, 'performance', 'charge-' || id, 'succeeded', amount, 'JPY', amount, 0,
                    'Synthetic', 'synthetic', ?, ?, '{}'::jsonb, now(), now()
                FROM (SELECT buyers.*, CASE WHEN email_normalized = 'charge-1@example.test' THEN 50 ELSE 100 END AS amount FROM buyers) b
                RETURNING id
            )
            INSERT INTO payment_commercial_classifications(payment_id, classification, reason)
            SELECT id, ?, ? FROM purchases
            SQL, [$this->rankUser()->password_hash, $start, $start,
                $commercial ? 'commercial' : 'test', $commercial ? 'provider_live_mode' : 'provider_test_mode']);
        $report = app(\App\Domain\Reporting\Services\V2GachaPurchaseRightReport::class);
        $started = hrtime(true);
        $first = $report->page($context, $gacha->public_id, []);
        self::assertCount(50, $first['data']);
        self::assertTrue($first['has_more']);
        $last = $report->page($context, $gacha->public_id, ['page' => 201]);
        self::assertFalse($last['has_more']);
        self::assertSame('0', $last['data'][0]->remaining_count);
        $csv = $report->export($context, $gacha->public_id, ['remaining_only' => 'true']);
        ob_start();
        $csv->sendContent();
        self::assertSame(10001, substr_count(ob_get_clean(), "\n"));
        try {
            $report->export($context, $gacha->public_id, []);
            self::fail('The streaming export exceeded its row limit.');
        } catch (\App\Domain\Reporting\Exceptions\V2ReportingException $e) {
            self::assertSame('EXPORT_ASYNC_REQUIRED', $e->errorCode);
        }
        $exports = app(\App\Domain\Reporting\Services\V2ExportService::class);
        $filters = ['report_type' => 'gacha_purchase_rights', 'period_type' => 'gacha', 'gacha_id' => $gacha->public_id, 'remaining_only' => false];
        $job = $exports->createJob($context, 'charge-bulk-export', $filters);
        self::assertSame($job['export_job_id'], $exports->createJob($context, 'charge-bulk-export', $filters)['export_job_id']);
        self::assertSame(1, app(\App\Domain\Reporting\Services\V2ExportWorker::class)->run('charge-test', 1));
        $completed = $exports->job($context, $job['export_job_id']);
        self::assertSame('completed', $completed['status'], (string) $completed['failure_code']);
        self::assertSame(10001, $completed['row_count']);
        self::assertSame($job['export_job_id'], $exports->download($context, $job['export_job_id'])['export_job_id']);
        ob_start();
        $exports->file($context, $job['export_job_id'])->sendContent();
        $file = ob_get_clean();
        self::assertSame(10002, substr_count($file, "\n"));
        self::assertSame($completed['sha256'], hash('sha256', $file));
        $operatorSession = $this->rankAdmin();
        $operatorRole = \App\Domain\Identity\Enums\V2AdminRole::Operator;
        DB::table('admins')->where('id', $operatorSession->adminId)->update(['role' => $operatorRole->value]);
        $operator = new \App\Domain\Identity\Contracts\V2AdminAuthorizationContext(
            $operatorSession->adminId, $operatorSession->adminPublicId, $operatorRole,
            $operatorSession->sessionIdHash, $operatorSession->sessionCorrelationHash, $operatorSession->requestId
        );
        foreach ([fn () => $report->page($operator, $gacha->public_id, []),
            fn () => $exports->createJob($operator, 'forbidden-charge-export', $filters),
            fn () => $exports->download($operator, $job['export_job_id']),
            fn () => $exports->file($operator, $job['export_job_id'])] as $operation) {
            try {
                $operation();
                self::fail('An Operator accessed a financial report.');
            } catch (\App\Domain\Identity\Exceptions\V2AuthenticationException $error) {
                self::assertSame('AUTHORIZATION_DENIED', $error->errorCode);
            }
        }
        fwrite(STDOUT, sprintf("Purchase rights: 10001 buyers, page/stream/async/download %.3fs\n", (hrtime(true) - $started) / 1e9));
    }

    #[DataProvider('paymentScopes')]
    public function test_queued_rights_csv_uses_one_event_cutoff_for_buyers_draws_and_adjustments(bool $commercial): void
    {
        if (! $commercial) {
            $this->oldTestIdentity();
        }
        \Illuminate\Support\Facades\Storage::fake('local');
        $end = CarbonImmutable::parse(DB::selectOne('select current_timestamp as at')->at)->addHour()->startOfSecond();
        $cutoff = $end->subMinute();
        $gacha = $this->rankGacha(overrides: ['purchase_right_unit_amount' => 100, 'publish_end_at' => $end->toIso8601String()]);
        $this->rankClock($cutoff->subSecond()->toIso8601String());
        $buyer = $this->fundedRankUser(1);
        $atCutoff = $this->rankUser();
        $afterCutoff = $this->rankUser();
        $refundPayment = $this->settleRankPayment($buyer, 300, commercial: $commercial);
        $chargebackPayment = $this->settleRankPayment($buyer, 400, commercial: $commercial);
        $context = $this->rankAdmin();
        $adjustments = app(V2AdminPaymentAdjustmentService::class);
        $refund = $adjustments->write($context, $refundPayment->public_id, 'refund', ['reason' => 'Synthetic cutoff refund'], (string) Str::uuid7());

        $this->rankClock($cutoff->toIso8601String());
        $this->settleRankPayment($buyer, 200, commercial: $commercial);
        $this->settleRankPayment($atCutoff, 100, commercial: $commercial);
        $this->rankDraw($buyer, $gacha);
        $filters = ['report_type' => 'gacha_purchase_rights', 'period_type' => 'gacha', 'gacha_id' => $gacha->public_id];
        $exports = app(\App\Domain\Reporting\Services\V2ExportService::class);
        $first = $exports->createJob($context, 'rights-cutoff-first', $filters);
        self::assertTrue($cutoff->equalTo(CarbonImmutable::parse($first['data_cutoff_at'])));

        $this->rankClock($cutoff->addSecond()->toIso8601String());
        $this->settleRankPayment($buyer, 500, commercial: $commercial);
        $this->settleRankPayment($afterCutoff, 100, commercial: $commercial);
        $this->rankDraw($buyer, $gacha);

        $this->rankClock($end->addSecond()->toIso8601String());
        $this->settleRankPayment($buyer, 1000, providerAt: $end->subSecond()->toIso8601String(), commercial: $commercial);
        $this->settleRankPayment($buyer, 600, providerAt: $end->toIso8601String(), commercial: $commercial);
        $adjustments->write($context, $refundPayment->public_id, 'complete', ['reason' => 'Synthetic cutoff refund',
            'provider_refund_confirmed' => true], (string) Str::uuid7(), $refund['data']['id']);
        $adjustments->write($context, $chargebackPayment->public_id, 'chargeback', ['reason' => 'Synthetic cutoff chargeback'], (string) Str::uuid7());
        $second = $exports->createJob($context, 'rights-cutoff-second', $filters);

        $this->rankClock($end->addSeconds(2)->toIso8601String());
        self::assertSame(2, app(\App\Domain\Reporting\Services\V2ExportWorker::class)->run('charge-cutoff-test', 2));
        $readCsv = function (array $job) use ($exports, $context): array {
            $id = $job['export_job_id'];
            $completed = $exports->job($context, $id);
            self::assertSame('completed', $completed['status'], (string) $completed['failure_code']);
            ob_start();
            $exports->file($context, $id)->sendContent();
            $lines = explode("\n", rtrim(ob_get_clean(), "\n"));
            return array_slice($lines, 1);
        };
        self::assertEqualsCanonicalizing([
            $buyer->public_id.',900,9,1,8', $atCutoff->public_id.',100,1,0,1',
        ], $readCsv($first));
        self::assertEqualsCanonicalizing([
            $buyer->public_id.',1700,17,2,15', $atCutoff->public_id.',100,1,0,1', $afterCutoff->public_id.',100,1,0,1',
        ], $readCsv($second));
    }

    #[DataProvider('paymentScopes')]
    public function test_draw_request_rejects_five_with_insufficient_rights_or_coins_before_consuming_either(bool $commercial): void
    {
        if (! $commercial) {
            $this->oldTestIdentity();
        }
        $user = $this->fundedRankUser(1);
        $gacha = $this->rankGacha(overrides: ['purchase_right_unit_amount' => 100, 'allowed_draw_counts' => [1, 5], 'price_points' => 1500]);
        $start = CarbonImmutable::parse($gacha->first_published_at);
        $this->rankClock($start->addSeconds(30)->toIso8601String());
        foreach (['GACHA_PURCHASE_RIGHT_INSUFFICIENT', 'INSUFFICIENT_POINTS'] as $code) {
            if ($code === 'INSUFFICIENT_POINTS') {
                $this->settleRankPayment($user, 500, providerAt: $start->addSecond()->toIso8601String(), commercial: $commercial);
            }
            $before = DB::table('wallets')->where('user_id', $user->id)->sole();
            try {
                app(\App\Domain\Draw\Services\V2DrawService::class)->create($user, $gacha->public_id, 5, 'rights-'.Str::uuid7(), (string) Str::uuid7());
                self::fail('The draw should have been rejected.');
            } catch (V2DrawException $e) {
                self::assertSame($code, $e->errorCode);
                if ($code === 'GACHA_PURCHASE_RIGHT_INSUFFICIENT') {
                    self::assertSame(409, $e->status);
                }
            }
            self::assertEquals($before, DB::table('wallets')->where('user_id', $user->id)->sole());
            self::assertSame(0, DB::table('draw_requests')->where('user_id', $user->id)->count());
        }
    }

    public function test_charge_rules_in_composition_and_numeric_boundaries(): void
    {
        foreach (['login_daily', 'signup_once'] as $type) {
            try {
                app(V2GachaCompositionService::class)->validate([...$this->rankGachaInput($type), 'purchase_right_unit_amount' => 1]);
                self::fail('Only standard Gacha may have rights.');
            } catch (V2CatalogException $error) {
                self::assertSame(['gacha_type' => ['STANDARD_ONLY']], $error->details['errors']);
            }
        }
        foreach (['purchase_count' => 1000000, 'purchase_amount' => 9007199254740991] as $field => $max) {
            foreach (['eq', 'gte', 'lt'] as $mode) {
                foreach ([$mode === 'eq' ? 0 : 1, $max - 1, $max] as $value) {
                    $input = [$field.'_mode' => $mode, $field.'_value' => $value];
                    self::assertSame($value, V2GachaPurchaseCondition::validate($input)[$field.'_value']);
                }
                foreach ([-1, 1.5, $max + 1] as $bad) {
                    try {
                        V2GachaPurchaseCondition::validate([$field.'_mode' => $mode, $field.'_value' => $bad]);
                        self::fail('Invalid numeric condition accepted.');
                    } catch (V2CatalogException $error) {
                        self::assertArrayHasKey($field.'_value', $error->details['errors']);
                    }
                }
            }
        }
    }

    public function test_withdrawing_all_stock_closes_charge_gacha_and_forbids_restock(): void
    {
        $gacha = $this->rankGacha(overrides: ['purchase_right_unit_amount' => 5000]);
        $context = $this->rankAdmin();
        $changeQuantity = function (int $relationId, int $available, ?int $total = null) use ($gacha, $context): void {
            $version = DB::table('catalog_gacha_versions')->where('id', $gacha->published_version_id)->sole();
            $relation = DB::table('catalog_gacha_version_prizes')->where('id', $relationId)->sole();
            $prize = DB::table('catalog_prizes')->where('id', $relation->prize_id)->sole();
            $inventory = DB::table('prize_inventories')->where('gacha_version_prize_id', $relationId)->sole();
            $rank = DB::table('catalog_gacha_ranks as r')->join('catalog_rank_masters as m', 'm.id', '=', 'r.rank_master_id')
                ->where('r.id', $relation->gacha_rank_id)->value('m.public_id');
            app(\App\Domain\Catalog\Services\V2CatalogMasterMutationService::class)->updateGachaRankPrize(
                $context, $gacha->public_id, $version->public_id, $rank, $prize->public_id, (string) Str::uuid7(), [
                    'presentation_asset_id' => DB::table('catalog_presentation_assets')->where('id', $relation->presentation_asset_id)->value('public_id'),
                    'name' => $relation->display_name, 'total_inventory' => $total ?? (int) $inventory->total_quantity,
                    'available_inventory' => $available, 'exchange_points' => (int) $relation->exchange_points,
                    'cost_price' => (int) $relation->cost_price, 'is_active' => (bool) $relation->is_visible,
                    'expected_revision' => (int) $prize->revision, 'expected_version_revision' => (int) $version->revision,
                    'expected_inventory_revision' => (int) $inventory->lock_version, 'inventory_reason' => 'Synthetic stock withdrawal',
                ]);
        };
        $ids = DB::table('catalog_gacha_version_prizes')->where('gacha_version_id', $gacha->published_version_id)->pluck('id');
        $master = DB::table('catalog_gachas')->where('id', $gacha->id);
        foreach ($ids as $id) {
            self::assertNull($master->value('purchase_right_closed_at'));
            $changeQuantity($id, 0, $id === $ids->first() ? 99 : null);
        }
        $closedAt = $master->value('purchase_right_closed_at');
        self::assertNotNull($closedAt);
        try {
            $changeQuantity($ids->first(), 1);
            self::fail('Restocking a closed charge Gacha succeeded.');
        } catch (V2CatalogException $e) {
            self::assertSame(409, $e->status);
            self::assertSame(['available_inventory' => ['RESTOCK_CLOSED']], $e->details['errors']);
        }
        try {
            $changeQuantity($ids->first(), 0, 100);
            self::fail('Increasing total inventory after closure succeeded.');
        } catch (V2CatalogException $e) {
            self::assertSame(409, $e->status);
            self::assertSame(['total_inventory' => ['RESTOCK_CLOSED']], $e->details['errors']);
        }
        $inventory = DB::table('prize_inventories')->where('gacha_version_prize_id', $ids->first())->sole();
        self::assertSame(0, (int) $inventory->available_quantity);
        self::assertSame(99, (int) $inventory->total_quantity);
        self::assertSame($closedAt, $master->value('purchase_right_closed_at'));
        $this->rejectSql(fn () => $master->update(['purchase_right_closed_at' => null, 'revision' => DB::raw('revision + 1')]));
        $state = app(V2CatalogReadService::class)->presentationState($gacha->public_id, null);
        self::assertTrue($state['purchase_right']['closed']);
        self::assertSame('sold_out', $state['ineligible_reason']);
    }

    public function test_unpublished_charge_copy_uses_last_published_settings(): void
    {
        $gacha = $this->rankGacha(overrides: [
            'purchase_right_unit_amount' => 50, 'purchase_right_max_count' => 4, 'effect_series' => 'pokezou',
        ]);
        self::assertSame('pokezou', $gacha->current_effect_series);
        $master = DB::table('catalog_gachas')->where('id', $gacha->id);
        foreach (['iseki', null] as $series) {
            $master->update(['current_effect_series' => $series, 'revision' => DB::raw('revision + 1')]);
            $gacha = (clone $master)->sole();
            self::assertNull($gacha->purchase_right_closed_at);
            self::assertSame($series, app(V2GachaCopyService::class)->projection($gacha->public_id, true)['effect_series']);
        }
        $catalog = app(\App\Domain\Catalog\Services\V2CatalogMasterMutationService::class);
        $catalog->unpublishGacha($this->rankAdmin(), $gacha->public_id, (string) Str::uuid7(), ['expected_gacha_revision' => $gacha->revision]);
        $closed = DB::table('catalog_gachas')->where('id', $gacha->id)->sole();
        self::assertSame($closed->public_deactivated_at, $closed->purchase_right_closed_at);
        $source = app(V2GachaCopyService::class)->projection($gacha->public_id, true);
        self::assertSame(50, $source['purchase_right_unit_amount']);
        self::assertSame(4, $source['purchase_right_max_count']);
        self::assertNull($source['effect_series']);
        self::assertArrayNotHasKey('purchase_right_closed_at', $source);
        $composition = app(V2GachaCompositionService::class);
        $source['publish_start_at'] = CarbonImmutable::parse($gacha->current_publish_start_at)->toIso8601String();
        $copy = $composition->save($composition->validate($source), null, null, $this->rankAdmin());
        $newMaster = DB::table('catalog_gachas')->where('id', $copy->id)->sole();
        self::assertNotEquals($gacha->id, $newMaster->id);
        self::assertNull($newMaster->first_published_at);
        self::assertNull($newMaster->purchase_right_closed_at);
        self::assertSame(0, DB::table('gacha_draw_states')->where('gacha_id', $copy->id)->count());
    }

    public function test_elapsed_deadline_blocks_resume_and_edits_before_persisting_the_first_end(): void
    {
        $gacha = $this->rankGacha(overrides: ['purchase_right_unit_amount' => 10]);
        $catalog = app(\App\Domain\Catalog\Services\V2CatalogMasterMutationService::class);
        $context = $this->rankAdmin();
        $master = DB::table('catalog_gachas')->where('id', $gacha->id);
        $catalog->pauseGachaSales($context, $gacha->public_id, (string) Str::uuid7(), [
            'expected_gacha_revision' => (int) $gacha->revision, 'reason_code' => 'operations_review',
        ]);
        $core = $this->rankGachaInput();
        unset($core['gacha_type'], $core['ranks'], $core['prizes'], $core['minimum_exchange_points'], $core['use_default_rank_video']);
        $paused = (clone $master)->sole();
        try {
            $catalog->updateGacha($context, $gacha->public_id, (string) Str::uuid7(), [
                ...$core, 'purchase_right_unit_amount' => 11, 'expected_revision' => (int) $paused->revision,
                'expected_version_revision' => (int) DB::table('catalog_gacha_versions')->where('id', $paused->published_version_id)->value('revision'),
            ]);
            self::fail('Paused purchase conditions changed.');
        } catch (V2CatalogException $error) {
            self::assertSame(409, $error->status);
            self::assertSame(['purchase_right_unit_amount' => ['PURCHASE_CONDITIONS_LOCKED']], $error->details['errors']);
        }
        self::assertEquals($paused, (clone $master)->sole());
        $master->update(['current_publish_end_at' => DB::raw("date_trunc('second', statement_timestamp())"),
            'revision' => DB::raw('revision + 1')]);
        $ended = (clone $master)->sole();
        self::assertNull($ended->purchase_right_closed_at);
        foreach ([null, '2030-01-01T00:00:00Z'] as $newEnd) {
            $this->assertEndLocked($ended, $newEnd);
        }
        try {
            $catalog->resumeGachaSales($context, $gacha->public_id, (string) Str::uuid7(), ['expected_gacha_revision' => (int) $ended->revision]);
            self::fail('Expired charge Gacha resumed.');
        } catch (V2CatalogException $error) {
            self::assertSame(422, $error->status);
        }
        $this->rejectSql(fn () => $master->update(['current_publish_end_at' => null, 'revision' => DB::raw('revision + 1')]));
        $catalog->unpublishGacha($context, $gacha->public_id, (string) Str::uuid7(), ['expected_gacha_revision' => (int) $ended->revision]);
        self::assertSame($ended->current_publish_end_at, DB::table('catalog_gachas')->where('id', $gacha->id)->value('purchase_right_closed_at'));
    }

    #[DataProvider('paymentScopes')]
    public function test_deadline_without_saved_close_accepts_late_in_period_success_and_refund(bool $commercial): void
    {
        if (! $commercial) {
            $this->oldTestIdentity();
        }
        $end = CarbonImmutable::parse(DB::selectOne('select current_timestamp as at')->at)->addHour()->startOfSecond();
        $gacha = $this->rankGacha(overrides: ['purchase_right_unit_amount' => 50, 'publish_end_at' => $end->toIso8601String()]);
        $start = CarbonImmutable::parse($gacha->first_published_at);
        $this->rankClock($end->addMinute()->toIso8601String());
        $user = $this->fundedRankUser(1);
        $payment = $this->settleRankPayment($user, 100, providerAt: $start->toIso8601String(), commercial: $commercial);
        $this->settleRankPayment($user, 150, providerAt: $end->toIso8601String(), commercial: $commercial);
        self::assertNull($gacha->purchase_right_closed_at);
        $state = app(V2CatalogReadService::class)->presentationState($gacha->public_id, $user);
        self::assertTrue($state['purchase_right']['closed']);
        self::assertSame('sale_ended', $state['ineligible_reason']);
        self::assertSame('100', $state['purchase_right']['counted_amount']);
        $context = $this->rankAdmin();
        $report = app(\App\Domain\Reporting\Services\V2GachaPurchaseRightReport::class);
        self::assertSame('100', $report->page($context, $gacha->public_id, [])['data'][0]->counted_amount);
        $adjustments = app(V2AdminPaymentAdjustmentService::class);
        $refund = $adjustments->write($context, $payment->public_id, 'refund', ['reason' => 'Synthetic refund'], (string) Str::uuid7());
        $adjustments->write($context, $payment->public_id, 'complete', ['reason' => 'Synthetic refund', 'provider_refund_confirmed' => true],
            (string) Str::uuid7(), $refund['data']['id']);
        self::assertSame('0', $report->page($context, $gacha->public_id, [])['data'][0]->counted_amount);
        self::assertSame([], $report->page($context, $gacha->public_id, ['remaining_only' => 'true'])['data']);
    }

    #[DataProvider('paymentScopes')]
    public function test_paused_purchases_resume_and_refund_shortfall_is_precise(bool $commercial): void
    {
        if (! $commercial) {
            $this->oldTestIdentity();
        }
        $catalog = app(\App\Domain\Catalog\Services\V2CatalogMasterMutationService::class);
        $gacha = $this->rankGacha(overrides: ['purchase_right_unit_amount' => 100]);
        $start = CarbonImmutable::parse($gacha->first_published_at);
        $this->rankClock($start->addMinutes(5)->toIso8601String());
        $context = $this->rankAdmin();
        $user = $this->fundedRankUser(1);
        $state = fn () => app(V2CatalogReadService::class)->presentationState($gacha->public_id, $user);
        $master = DB::table('catalog_gachas')->where('id', $gacha->id);
        $catalog->pauseGachaSales($context, $gacha->public_id, (string) Str::uuid7(), [
            'expected_gacha_revision' => (int) $master->value('revision'), 'reason_code' => 'operations_review',
        ]);
        self::assertSame('sales_paused', $state()['ineligible_reason']);
        self::assertFalse($state()['purchase_right']['closed']);
        $this->settleRankPayment($user, 100, providerAt: $start->addSecond()->toIso8601String(), commercial: $commercial);
        $refundable = $this->settleRankPayment($user, 100, providerAt: $start->addSeconds(2)->toIso8601String(), commercial: $commercial);
        self::assertSame('2', $state()['purchase_right']['remaining_count']);
        $catalog->resumeGachaSales($context, $gacha->public_id, (string) Str::uuid7(), ['expected_gacha_revision' => (int) $master->value('revision')]);
        $this->rankDraw($user, $gacha);
        $this->rankDraw($user, $gacha);
        $refunds = app(V2AdminPaymentAdjustmentService::class);
        $refund = $refunds->write($context, $refundable->public_id, 'refund', ['reason' => 'Synthetic refund'], (string) Str::uuid7());
        $refunds->write($context, $refundable->public_id, 'complete', ['reason' => 'Synthetic refund', 'provider_refund_confirmed' => true],
            (string) Str::uuid7(), $refund['data']['id']);
        self::assertSame('200', $state()['purchase_right']['amount_to_next']);
        self::assertSame('0', $state()['purchase_right']['remaining_count']);
        $window = (object) ['gacha_internal_id' => $gacha->id, 'purchase_right_unit_amount' => 9007199254740991,
            'purchase_right_max_count' => null, 'first_published_at' => $gacha->first_published_at, 'purchase_right_closed_at' => null, 'publish_end_at' => null];
        $exact = \App\Domain\Catalog\Services\V2GachaPurchaseRight::balances([$window], CarbonImmutable::now(), $user->id)->sole();
        self::assertSame('27021597764222873', $exact->amount_to_next);
        $window->purchase_right_max_count = 2;
        self::assertNull(\App\Domain\Catalog\Services\V2GachaPurchaseRight::balances([$window], CarbonImmutable::now(), $user->id)->sole()->amount_to_next);
        $this->settleRankPayment($user, 200, providerAt: $start->addSeconds(3)->toIso8601String(), commercial: $commercial);
        self::assertSame('1', $state()['purchase_right']['remaining_count']);
    }

    #[DataProvider('paymentScopes')]
    public function test_partial_draw_closes_at_sellout_and_refund_does_not_reverse_execution(bool $commercial): void
    {
        if (! $commercial) {
            $this->oldTestIdentity();
        }
        $prizes = $this->rankGachaInput()['prizes'];
        foreach ($prizes as &$prize) {
            $prize['initial_inventory'] = 1;
        }
        unset($prize);
        $gacha = $this->rankGacha(overrides: ['purchase_right_unit_amount' => 100, 'total_count' => count($prizes),
            'prizes' => $prizes, 'allowed_draw_counts' => [1, 5]]);
        $user = $this->fundedRankUser(1);
        $start = CarbonImmutable::parse($gacha->first_published_at);
        $this->rankClock($start->addMinute()->toIso8601String());
        $payment = $this->settleRankPayment($user, 500, providerAt: $start->addSecond()->toIso8601String(), commercial: $commercial);
        app(\App\Domain\Draw\Services\V2DrawService::class)->create($user, $gacha->public_id, 5, 'rights-partial-request', (string) Str::uuid7());
        $draw = DB::table('draw_requests')->where('user_id', $user->id)->sole();
        $this->assertEndLocked(DB::table('catalog_gachas')->where('id', $gacha->id)->sole(), '2030-01-01T00:00:00Z');
        self::assertSame(5, (int) $draw->requested_count);
        self::assertSame(count($prizes), (int) $draw->executed_count);
        $closed = DB::table('catalog_gachas')->where('id', $gacha->id)->value('purchase_right_closed_at');
        self::assertSame(DB::table('gacha_draw_states')->where('id', $draw->gacha_draw_state_id)->value('sold_out_at'), $closed);
        $context = $this->rankAdmin();
        $refunds = app(V2AdminPaymentAdjustmentService::class);
        $refund = $refunds->write($context, $payment->public_id, 'refund', ['reason' => 'Synthetic refund'], (string) Str::uuid7());
        $refunds->write($context, $payment->public_id, 'complete', ['reason' => 'Synthetic refund', 'provider_refund_confirmed' => true],
            (string) Str::uuid7(), $refund['data']['id']);
        $state = app(V2CatalogReadService::class)->presentationState($gacha->public_id, $user);
        self::assertSame('sold_out', $state['ineligible_reason']);
        self::assertTrue($state['purchase_right']['closed']);
        self::assertSame((string) count($prizes), $state['purchase_right']['used_count']);
        self::assertSame('0', $state['purchase_right']['remaining_count']);
        self::assertSame((string) ((count($prizes) + 1) * 100), $state['purchase_right']['amount_to_next']);
    }

    private function assertEndLocked(object $ended, ?string $newEnd): void
    {
        $core = $this->rankGachaInput();
        unset($core['gacha_type'], $core['ranks'], $core['prizes'], $core['minimum_exchange_points'], $core['use_default_rank_video']);
        $version = DB::table('catalog_gacha_versions')->where('id', $ended->published_version_id)->sole();
        try {
            app(\App\Domain\Catalog\Services\V2CatalogMasterMutationService::class)->updateGacha(
                $this->rankAdmin(), $ended->public_id, (string) Str::uuid7(), [
                    ...$core, ...V2GachaPurchaseCondition::values($version), 'total_count' => (int) $version->total_count,
                    'allowed_draw_counts' => json_decode($version->allowed_draw_counts, true, flags: JSON_THROW_ON_ERROR),
                    'expected_revision' => (int) $ended->revision, 'publish_end_at' => $newEnd,
                    'expected_version_revision' => (int) $version->revision,
                ]
            );
            self::fail('Closed charge Gacha end changed.');
        } catch (V2CatalogException $error) {
            self::assertSame(409, $error->status, $error->getMessage());
            self::assertSame(['publish_end_at' => ['END_TIME_LOCKED']], $error->details['errors']);
        }
        self::assertEquals($ended, DB::table('catalog_gachas')->where('id', $ended->id)->sole());
    }

    private function rejectSql(callable $mutation): void
    {
        try {
            DB::transaction($mutation);
            self::fail('Invalid SQL mutation accepted.');
        } catch (QueryException $error) {
            self::assertContains($error->errorInfo[0], ['P0001', '23514']);
        }
    }

    public function test_contradictory_and_signup_purchase_conditions_are_rejected(): void
    {
        $service = app(V2GachaCompositionService::class);
        foreach ([
            ['purchase_right_unit_amount' => 0],
            ['purchase_right_unit_amount' => 9007199254740992],
            ['purchase_right_max_count' => 1],
            ['purchase_right_unit_amount' => 1, 'purchase_right_max_count' => 1000001],
            ['purchase_right_unit_amount' => 1, 'allowed_draw_counts' => [5]],
            ['purchase_right_unit_amount' => 1, 'purchase_amount_mode' => 'gte', 'purchase_amount_value' => 1],
            ['purchase_right_unit_amount' => 1, 'purchase_count_mode' => 'eq', 'purchase_count_value' => 0],
            ['purchase_right_unit_amount' => 1, 'purchase_count_mode' => 'lt', 'purchase_count_value' => 1],
            ['purchase_count_mode' => 'eq', 'purchase_count_value' => 0, 'purchase_amount_mode' => 'gte', 'purchase_amount_value' => 1],
            ['purchase_amount_mode' => 'lt', 'purchase_amount_value' => 1, 'purchase_count_mode' => 'eq', 'purchase_count_value' => 1],
            ['purchase_count_mode' => 'gte', 'purchase_count_value' => 0],
            ['purchase_count_mode' => 'eq', 'purchase_count_value' => 1000001],
        ] as $invalid) {
            try {
                $service->validate([...$this->rankGachaInput(), ...$invalid]);
                self::fail('Invalid purchase condition accepted.');
            } catch (V2CatalogException $error) {
                self::assertSame('CATALOG_MUTATION_INVALID', $error->errorCode);
            }
        }
        $this->expectException(V2CatalogException::class);
        $service->validate([...$this->rankGachaInput('signup_once'), 'purchase_count_mode' => 'eq', 'purchase_count_value' => 0]);
    }
}
