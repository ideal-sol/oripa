<?php

namespace Tests\V2;

use App\Domain\Catalog\Services\V2GameWorker;
use App\Domain\Catalog\Services\V2GameCsv;
use App\Domain\Catalog\Services\V2CatalogFixtureImporter;
use App\Domain\Catalog\Services\V2CatalogMasterMutationService;
use App\Domain\ContentContact\Services\V2ContentContactAdminService;
use App\Domain\Identity\Contracts\V2AdminAuthorizationContext;
use App\Domain\Identity\Enums\V2AdminRole;
use App\Domain\Identity\Enums\V2AdminState;
use App\Domain\Identity\Services\V2PasswordPolicy;
use App\Models\V2\Admin;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Storage;
use Illuminate\Support\Str;
use Tests\TestCase;


final class GameAdminTest extends TestCase
{
    use GameCatalogCases;
    use GameRoundsCases;
    use GameConcurrencyCases;

    private string $sessionToken;
    private const ROOT = '/admin/api/v2/catalog/game-gachas';
    private const REG = '/admin/api/v2/catalog/game-registry';
    private string $url;
    private string $game;
    private array $settings;
    private int $revision = 1;
    private V2AdminAuthorizationContext $context;
    private array $bannerInput;

    public function createApplication()
    {
        // The verification-only route is registered during boot, before setUp can set config.
        $previous = $_SERVER['GAME_PROBES'] ?? null;
        $_SERVER['GAME_PROBES'] = 'true';
        try {
            return parent::createApplication();
        } finally {
            if ($previous === null) {
                unset($_SERVER['GAME_PROBES']);
            } else {
                $_SERVER['GAME_PROBES'] = $previous;
            }
        }
    }

    protected function setUp(): void
    {
        parent::setUp();
        DB::beginTransaction();
        Storage::fake('local');
        config(['v2_identity.origins.admin' => 'https://admin.example.test']);
        app(V2CatalogFixtureImporter::class)->import(json_decode(file_get_contents(__DIR__.'/Fixtures/catalog-alpha.json'), true, 512, JSON_THROW_ON_ERROR));
        $this->context = $this->context();
        $csrf = str_repeat('a', 64);
        $this->withCredentials()->withUnencryptedCookie('__Host-oripa_admin_session', $this->sessionToken)
            ->withUnencryptedCookie('__Host-oripa_admin_xsrf', $csrf)->withServerVariables(['HTTPS' => 'on'])
            ->withHeaders(['Origin' => 'https://admin.example.test', 'Sec-Fetch-Site' => 'same-origin', 'X-XSRF-TOKEN' => $csrf]);
        $ranks = [];
        foreach (range(1, 6) as $n) {
            $ranks[] = app(V2CatalogMasterMutationService::class)->createRankMaster($this->context, (string) Str::uuid7(), [
                'rank_name' => $n.'等', 'lineup_image' => $this->image(), 'result_image' => $this->image(),
            ])['data']['id'];
        }
        $content = app(V2ContentContactAdminService::class);
        $category = $content->createBannerCategory($this->context, ['name' => 'ゲームガチャ'], (string) Str::uuid7());
        $asset = $content->uploadBannerAsset($this->context, $this->image(), (string) Str::uuid7());
        $this->bannerInput = ['title' => 'Library name', 'category_id' => $category['id'], 'asset_id' => $asset['id'], 'external_id' => 'CARD-001'];
        $content->createManagedBanner($this->context, $this->bannerInput, (string) Str::uuid7());
        $this->game = $this->send(self::REG.'/games', ['key' => 'mine', 'name' => 'Test'])->assertOk()->json('data.id');
        $build = $this->build('2026-12-14.1');
        $this->settings = ['title' => 'Test', 'description' => null, 'notices' => null, 'daily_limit' => 0,
            'presentation_asset_id' => '0198a001-0000-7000-8000-000000000005', 'category_id' => null, 'tag_ids' => [],
            'rank_ids' => $ranks, 'build_id' => $build, 'publish_start_at' => now()->subDay()->toISOString(), 'publish_end_at' => null];
        $id = $this->send(self::ROOT, $this->settings)->assertOk()->json('data.id');
        $this->url = self::ROOT.'/'.$id;
    }

    protected function tearDown(): void
    {
        while (DB::transactionLevel()) {
            DB::rollBack();
        }
        parent::tearDown();
    }

    private function send(string $url, array $body, string $method = 'POST')
    {
        return $this->withHeader('Idempotency-Key', (string) Str::uuid7())->json($method, $url, $body);
    }

    private function build(string $version): string
    {
        return $this->send(self::REG.'/builds', ['game_id' => $this->game, 'version' => $version,
            'interface_versions' => [1], 'memo' => null])->assertOk()->json('data.id');
    }

    private function mutate(string $path, array $input, int $status = 200, string $method = 'POST'): array
    {
        $r = $this->send($this->url.$path, ['expected_revision' => $this->revision] + $input, $method)->assertStatus($status);
        if ($status === 200) {
            $this->revision = $r->json('data.revision');
        }

        return $r->json();
    }

    private function confirmBuild(string $sale, ?string $recovery = null): void
    {
        $parent = DB::table('game_parents')->find(basename($this->url));
        $sources = \App\Domain\Catalog\Services\V2GameLifecycle::sources($parent);
        $measures = array_fill_keys(['sale_storage', 'sale_rounds', 'open_frames', 'sale_interface',
            'recovery_storage', 'recovery_rounds', 'recovery_interface'], []);
        $this->mutate('/confirm', ['sale_id' => $sale, 'recovery_id' => $recovery,
            'source_ids' => $sources, 'confirmed' => true, 'measures' => $measures]);
    }

    private function act(string $action, int $status = 200, array $input = []): void
    {
        $this->mutate('/actions', compact('action') + $input, $status);
    }

    private function detail(): array
    {
        return $this->getJson($this->url)->assertOk()->json();
    }

    private function add(int $price, bool $available = true): string
    {
        $this->mutate('/tiers', ['price_points' => $price, 'sort_order' => $price, 'available' => $available]);

        return '/tiers/'.DB::table('catalog_gachas')->where('gacha_type', 'game')->orderByDesc('id')->value('public_id');
    }

    private function file(string $csv): array
    {
        return ['file_name' => 'test.csv', 'content_base64' => base64_encode($csv)];
    }

    private function save(string $path, int $points = 1199): array
    {
        $file = $this->file("管理ID,交換ポイント,確率,原価,グレード\nCARD-001,{$points},100,1,ＰＳＡ１０");
        $plan = $this->send($this->url.$path.'/preview', ['expected_revision' => $this->revision] + $file)
            ->assertOk()->assertJsonPath('errors', [])->assertJsonPath('rows.0.grade_label', 'PSA10')->json();
        $body = $file + ['plan_checksum' => $plan['plan_checksum']];
        $this->mutate($path.'/import', $body);

        return $plan;
    }

    private function classification(bool $exchange, string $external = 'CARD-001', ?array $input = null)
    {
        $id = DB::table('content_banners')->where('external_id', $external)->value('public_id');

        return $this->send('/admin/api/v2/banner-management/banners/'.$id,
            ['exchange_only' => $exchange] + ($input ?? $this->bannerInput), 'PUT');
    }

    private function protectedUpdate(string $table, string $publicId, array $changes, string $reason = 'Game'): void
    {
        try {
            DB::transaction(fn () => DB::table($table)->where('public_id', $publicId)->update($changes));
            self::fail("Unprotected $table update");
        } catch (\Illuminate\Database\QueryException $error) {
            self::assertSame('P0001', (string) $error->getCode());
            self::assertStringContainsString($reason, $error->getMessage());
        }
    }

    public function test_draft_classification_is_checked_again_on_publication(): void
    {
        $this->save($this->add(1000));
        $this->classification(true)->assertOk();
        $issues = implode(' ', $this->detail()['issues']);
        self::assertStringContainsString('1000', $issues);
        self::assertStringContainsString('CARD-001', $issues);
        $this->act('publish', 409);
        $this->reserve(409);
        self::assertSame(0, DB::table('game_details')->count());
        $this->classification(false)->assertOk();
        $this->reserve();
        $this->classification(true)->assertConflict()->assertJsonPath('code', 'BANNER_CLASSIFICATION_IMMUTABLE');
    }

    public function test_published_and_removed_game_prize_protects_library_identity_and_image(): void
    {
        $content = app(V2ContentContactAdminService::class);
        $other = ['external_id' => 'ALIAS'] + $this->bannerInput;
        $content->createManagedBanner($this->context, $other, (string) Str::uuid7());
        $asset = $content->uploadBannerAsset($this->context, $this->image(), (string) Str::uuid7());
        $new = ['external_id' => 'SECOND', 'asset_id' => $asset['id']] + $this->bannerInput;
        $content->createManagedBanner($this->context, $new, (string) Str::uuid7());
        $this->save($path = $this->add(1000));
        $this->act('publish');
        $this->classification(true)->assertConflict()->assertJsonPath('code', 'BANNER_CLASSIFICATION_IMMUTABLE');
        $this->classification(true, 'ALIAS', $other)->assertConflict();
        $this->mutate($path.'/remove', []);
        $second = $this->add(2000);
        $file = $this->file("管理ID,交換ポイント,確率,原価\nSECOND,100,100,1");
        $plan = $this->send($this->url.$second.'/preview', ['expected_revision' => $this->revision] + $file)->assertOk()->json();
        $this->mutate($second.'/import', $file + ['plan_checksum' => $plan['plan_checksum']]);
        $this->act('publish');
        $this->classification(true)->assertConflict();
        foreach (['ALIAS', 'CARD-001'] as $external) {
            $this->protectedUpdate('content_banners', DB::table('content_banners')->where('external_id', $external)->value('public_id'),
                ['exchange_only' => true]);
        }
        $items = app(\App\Domain\Catalog\Services\V2CardInventoryService::class)->cards($this->context)['items'];
        self::assertSame(0, collect($items)->firstWhere('external_id', 'CARD-001')['allocation']);
        self::assertNull(DB::table('catalog_gachas')->where('gacha_type', 'game')->value('first_published_at'));
    }

    private const BANNERS = '/admin/api/v2/banner-management/banners';

    private function cardId(): string
    {
        return DB::table('content_banners')->where('external_id', 'CARD-001')->value('public_id');
    }

    private function ordinaryCard(): array
    {
        $input = $this->loginInput();
        $input['prizes'] = [[
            'external_id' => 'CARD-001', 'banner_id' => $this->cardId(),
            'presentation_asset_id' => $this->bannerInput['asset_id'], 'percentage' => null,
        ] + $input['prizes'][0]];

        return $this->send('/admin/api/v2/catalog/gacha-compositions', [
            'gacha_type' => 'standard', 'category_id' => DB::table('catalog_categories')->where('is_visible', true)->value('public_id'),
            'price_points' => 1000, 'minimum_exchange_points' => null, 'total_count' => 3,
            'daily_draw_limit' => 0,
        ] + $input)->assertCreated()->json('data');
    }

    private function exchangeDraft(): void
    {
        $this->classification(true)->assertOk();
        $g = $this->ordinaryCard();
        $this->classification(false)->assertOk();
        $draft = DB::table('catalog_gachas')->where('public_id', $g['id'])->firstOrFail();
        self::assertNull($draft->first_published_at);
        self::assertTrue(DB::table('catalog_prizes')->where('gacha_id', $draft->id)
            ->where('external_id', 'CARD-001')->value('exchange_only'));
    }

    private function bannerChange(string $operation)
    {
        $url = self::BANNERS.'/'.$this->cardId();
        $b = ['external_id' => 'ALT', 'exchange_only' => true] + $this->bannerInput;
        if ($operation === 'create') {
            return $this->send(self::BANNERS, $b);
        }
        if (in_array($operation, ['replace', 'omitted'], true)) {
            $service = app(V2ContentContactAdminService::class);
            $asset = $service->uploadBannerAsset($this->context, $this->image(), (string) Str::uuid7());
            $other = $service->createManagedBanner($this->context, ['asset_id' => $asset['id']] + $b, (string) Str::uuid7());
            if ($operation === 'omitted') {
                unset($b['exchange_only']);
            }

            return $this->send(self::BANNERS.'/'.$other['id'], $b, 'PUT');
        }
        if ($operation === 'archive') {
            return $this->send($url, [], 'DELETE');
        }

        return $this->send($url, ['external_id' => $operation === 'clear' ? null : 'RENAMED'] + $this->bannerInput, 'PUT');
    }

    private function disableRank(string $id, bool $used, bool $confirmed)
    {
        $url = '/admin/api/v2/catalog/ranks/'.$id;
        $rank = $this->getJson($url)->assertOk()->json('data');
        self::assertSame($used, $rank['has_usage']);
        self::assertSame($confirmed, $rank['used_by_published_gacha']);

        return $this->send($url, ['expected_revision' => $rank['revision'], 'rank_name' => $rank['rank_name'],
            'show_total_stock' => $rank['show_total_stock'], 'status' => 'inactive'], 'PUT');
    }

    public function test_exchange_draft_blocks_game_import_even_after_library_reclassification(): void
    {
        $this->exchangeDraft();
        $path = $this->add(1000);
        $file = $this->file("管理ID,交換ポイント,確率,原価\nCARD-001,1199,100,1");
        $plan = $this->send($this->url.$path.'/preview', ['expected_revision' => $this->revision] + $file)->assertOk()->json();
        self::assertStringContainsString('2行目 管理ID CARD-001', $plan['errors'][0]);
        $this->mutate($path.'/import', $file + ['plan_checksum' => $plan['plan_checksum']], 422);
        self::assertSame(0, DB::table('game_sets')->count());
        self::assertNull(collect(app(\App\Domain\Catalog\Services\V2CardInventoryService::class)
            ->cards($this->context)['items'])->firstWhere('external_id', 'CARD-001'));
    }

    public function test_exchange_draft_created_after_import_blocks_both_commits(): void
    {
        $this->save($this->add(1000));
        $this->exchangeDraft();
        $issues = implode(' ', $this->detail()['issues']);
        self::assertStringContainsString('1000コイン 管理ID CARD-001', $issues);
        self::assertStringContainsString('交換専用', $issues);
        $this->act('publish', 409);
        $this->reserve(409);
        foreach (['game_releases', 'game_details', 'game_schedules'] as $table) {
            self::assertSame(0, DB::table($table)->count());
        }
    }

    public static function bannerChanges(): iterable
    {
        foreach (['initial', 'live', 'paused', 'next'] as $state) {
            foreach (['create', 'replace', 'omitted', 'rename', 'clear', 'archive'] as $op) {
                yield "$state $op" => [$state, $op];
            }
        }
    }

    private function importOther(string $path): void
    {
        $service = app(V2ContentContactAdminService::class);
        $image = $service->uploadBannerAsset($this->context, $this->image(), (string) Str::uuid7());
        $service->createManagedBanner($this->context, ['external_id' => 'OTHER', 'asset_id' => $image['id']]
            + $this->bannerInput, (string) Str::uuid7());
        $file = $this->file("管理ID,交換ポイント,確率,原価\nOTHER,100,100,1");
        $plan = $this->send($this->url.$path.'/preview', ['expected_revision' => $this->revision] + $file)->assertOk()->json();
        $this->mutate($path.'/import', $file + ['plan_checksum' => $plan['plan_checksum']]);
    }

    private function liveTiers(): array
    {
        return DB::table('game_details')->where('release_id', $this->detail()['current_id'])->orderBy('gacha_id')
            ->get(['gacha_id', 'version_id', 'probability_id', 'price_points', 'sort_order', 'available'])->all();
    }

    #[\PHPUnit\Framework\Attributes\DataProvider('bannerChanges')]
    public function test_banner_writes_cannot_break_reservations_or_switches(string $state, string $op): void
    {
        $second = $this->build('second');
        $this->importOther($this->add(2000));
        if ($state === 'next') {
            $this->act('publish');
        }
        $this->save($this->add(1000));
        if (in_array($state, ['live', 'paused'], true)) {
            $this->act('publish');
        }
        if ($state === 'paused') {
            $this->act('pause');
        } elseif ($state !== 'live') {
            $this->reserve();
        }
        $before = $this->detail();
        $counts = fn () => array_map(fn ($table) => DB::table($table)->count(),
            ['content_banners', 'content_versions', 'content_version_assets']);
        $prior = $counts();
        $this->bannerChange($op)->assertConflict()->assertJsonPath('code', 'BANNER_CLASSIFICATION_IMMUTABLE');
        // The two image replacement cases legitimately created B with image Y first.
        self::assertSame(in_array($op, ['replace', 'omitted'], true)
            ? array_map(fn ($n) => $n + 1, $prior) : $prior, $counts());
        $this->send(self::BANNERS.'/'.$this->cardId(), ['title' => 'Updated'] + $this->bannerInput, 'PUT')->assertOk();
        if (! $before['next_id']) {
            $this->reserve();
        }
        $next = $this->detail()['next_id'];
        $this->act('switch', 409, ['build_id' => $second]);
        $claim = $this->due();
        $worker = app(V2GameWorker::class);
        self::assertTrue($worker->complete($claim));
        self::assertFalse($worker->complete($claim));
        $after = $this->detail();
        $this->revision = $after['revision'];
        self::assertSame($next, $after['current_id']);
        self::assertSame($state === 'paused' ? 'paused' : 'live', $after['state']);
        self::assertSame('completed', DB::table('game_schedules')->value('status'));
        $tiers = $this->liveTiers();
        self::assertCount(2, $tiers);
        foreach ([$second, $this->settings['build_id']] as $build) {
            $this->confirmBuild($build);
            $this->act('switch', 200, ['build_id' => $build]);
            self::assertSame($build, DB::table('game_releases')->where('id', $this->detail()['current_id'])->value('build_id'));
            self::assertEquals($tiers, $this->liveTiers());
        }
    }

    private function bannerSnapshot(): array
    {
        $snapshot = [];
        foreach (['content_banners', 'content_versions', 'content_version_assets', 'audit_logs', 'idempotency_records'] as $table) {
            $rows = DB::table($table)->orderBy('id');
            if ($table === 'audit_logs') {
                $rows->where('outcome', 'success');
            }
            $snapshot[$table] = $rows->get()->map(fn ($row) => hash('sha256', serialize($row)))->all();
        }

        return $snapshot;
    }

    public static function cancelledImages(): iterable
    {
        foreach (['initial', 'next'] as $state) {
            foreach (['create', 'replace', 'omitted', 'immediate'] as $op) {
                yield "$state $op" => [$state, $op];
            }
        }
    }

    #[\PHPUnit\Framework\Attributes\DataProvider('cancelledImages')]
    public function test_cancelled_image_can_be_published_again(string $state, string $op): void
    {
        $this->importOther($this->add(2000));
        if ($state === 'next') {
            $this->act('publish');
        }
        $current = $this->detail()['current_id'];
        $this->save($path = $this->add(1000));
        $this->reserve();
        $scheduled = $this->detail();
        $this->act('cancel');
        $before = $this->detail();
        self::assertSame($current, $before['current_id']);
        self::assertNull($before['next_id']);
        self::assertSame($scheduled['tiers'], $before['tiers']);
        self::assertSame(2, DB::table('game_details')->where('release_id', $scheduled['next_id'])->count());
        $x = DB::table('catalog_presentation_assets')->where('public_id', $this->bannerInput['asset_id'])->value('id');
        self::assertFalse(DB::scalar('SELECT game_live_prize(?,?)', ['CARD-001', $x]));
        $revision = ['expected_revision' => $before['revision']];
        $this->send($this->url.'/preflight', $revision)->assertOk()->assertJsonPath('issues', []);

        $b = ['external_id' => 'ALT', 'exchange_only' => true] + $this->bannerInput;
        $url = self::BANNERS;
        $method = 'POST';
        if (in_array($op, ['replace', 'omitted'], true)) {
            $y = app(V2ContentContactAdminService::class)->uploadBannerAsset($this->context, $this->image(), (string) Str::uuid7());
            self::assertNotSame($this->bannerInput['asset_id'], $y['id']);
            $url .= '/'.$this->send($url, ['asset_id' => $y['id']] + $b)->assertCreated()->json('id');
            $method = 'PUT';
            if ($op === 'omitted') {
                unset($b['exchange_only']);
            }
        }
        $snapshot = $this->bannerSnapshot();
        $this->send($url, $b, $method)->assertConflict()->assertJsonPath('code', 'BANNER_CLASSIFICATION_IMMUTABLE');
        self::assertSame($snapshot, $this->bannerSnapshot());
        self::assertSame($before, $this->detail());
        $this->send($this->url.'/preflight', $revision)->assertOk()->assertJsonPath('issues', []);
        $file = $this->file("管理ID,交換ポイント,確率,原価,グレード\nCARD-001,1199,100,1,ＰＳＡ１０");
        $this->send($this->url.$path.'/preview', $revision + $file)->assertOk()->assertJsonPath('errors', []);
        $this->revision = $before['revision'];
        if ($op === 'immediate') {
            $this->act('publish');
        } else {
            $this->reserve();
            $retry = $this->detail();
            self::assertSame($current, $retry['current_id']);
            self::assertNotSame($scheduled['next_id'], $retry['next_id']);
            $claim = $this->due();
            $worker = app(V2GameWorker::class);
            self::assertTrue($worker->complete($claim));
            self::assertFalse($worker->complete($claim));
            self::assertNull($worker->claim());
            self::assertSame($retry['next_id'], $this->detail()['current_id']);
            $states = DB::table('game_schedules')->pluck('status', 'release_id');
            self::assertCount(2, $states);
            self::assertSame('cancelled', $states[$scheduled['next_id']]);
            self::assertSame('completed', $states[$retry['next_id']]);
        }
        $after = $this->detail();
        self::assertSame('live', $after['state']);
        $live = collect($after['releases'])->firstWhere('id', $after['current_id']);
        self::assertCount(2, $live['tiers']);
        self::assertSame(array_column($before['tiers'], 'version_id'), array_column($live['tiers'], 'version_id'));
    }

    public static function historicalImages(): iterable
    {
        foreach (['expired', 'replaced', 'ended', 'processing'] as $state) {
            foreach (['create', 'replace', 'omitted'] as $op) {
                yield "$state $op" => [$state, $op];
            }
        }
    }

    #[\PHPUnit\Framework\Attributes\DataProvider('historicalImages')]
    public function test_image_protection_follows_confirmed_details(string $state, string $op): void
    {
        $this->save($path = $this->add(1000));
        if ($state === 'expired' || $state === 'processing') {
            $this->reserve();
            $claim = $this->due();
            if ($state === 'expired') {
                DB::table('game_parents')->update(['publish_end_at' => DB::raw('clock_timestamp()')]);
                self::assertTrue(app(V2GameWorker::class)->complete($claim));
            }
            self::assertSame($state, DB::table('game_schedules')->value('status'));
        } else {
            $this->act('publish');
            if ($state === 'ended') {
                $this->act('end');
            } else {
                $this->mutate($path.'/remove', []);
                $this->importOther($this->add(2000));
                $this->act('publish');
            }
        }
        $x = DB::table('catalog_presentation_assets')->where('public_id', $this->bannerInput['asset_id'])->value('id');
        self::assertSame($state === 'processing', DB::scalar('SELECT game_live_prize(?,?)', ['CARD-001', $x]));
        $this->bannerChange($op)->assertConflict()->assertJsonPath('code', 'BANNER_CLASSIFICATION_IMMUTABLE');
    }

    public function test_candidate_alone_does_not_reserve_the_image(): void
    {
        $this->save($path = $this->add(1000));
        $this->bannerChange('create')->assertCreated();
        $file = $this->file("管理ID,交換ポイント,確率,原価\nCARD-001,1199,100,1");
        $plan = $this->send($this->url.$path.'/preview', ['expected_revision' => $this->revision] + $file)->assertOk()->json();
        self::assertStringContainsString('CARD-001', $plan['errors'][0]);
        $this->mutate($path.'/import', $file + ['plan_checksum' => $plan['plan_checksum']], 422);
        $this->act('publish', 409);
        $this->reserve(409);
        self::assertSame(0, DB::table('game_details')->count());
    }

    private function extraRank(string $name): string
    {
        return app(V2CatalogMasterMutationService::class)->createRankMaster($this->context, (string) Str::uuid7(), [
            'rank_name' => $name, 'lineup_image' => $this->image(), 'result_image' => $this->image(),
        ])['data']['id'];
    }

    public function test_empty_rank_slots_preserve_separate_draft_and_frozen_mappings(): void
    {
        $id = $this->settings['rank_ids'][0];
        $this->disableRank($id, true, false)->assertConflict();
        $this->protectedUpdate('catalog_rank_masters', $id, ['status' => 'inactive', 'revision' => 2]);
        $this->save($path = $this->add(1000));
        self::assertSame([6], DB::table('catalog_gacha_version_prizes')->whereNotNull('game_rank')->pluck('game_rank')->all());
        $this->reserve();
        $this->disableRank($id, true, true)->assertConflict();
        $this->mutate('', ['daily_limit' => 7] + $this->settings, 200, 'PUT');
        self::assertSame($this->settings['rank_ids'], $this->detail()['rank_ids']);
        $this->save($path);
        $draft = $this->settings;
        $draft['rank_ids'][0] = $new = $this->extraRank('New');
        $this->mutate('', $draft, 200, 'PUT');
        $this->disableRank($new, true, false)->assertConflict();
        $this->disableRank($id, true, true)->assertConflict();
        $this->save($path);
        $frozen = DB::table('game_releases')->value('rank_revisions');
        self::assertTrue(app(V2GameWorker::class)->complete($this->due()));
        $current = $this->detail();
        $this->revision = $current['revision'];
        self::assertSame($draft['rank_ids'], $current['rank_ids']);
        self::assertSame($this->settings['rank_ids'], $current['releases'][0]['rank_ids']);
        $another = $this->build('another');
        $this->confirmBuild($another);
        $this->act('switch', 200, ['build_id' => $another]);
        self::assertSame([$frozen], DB::table('game_releases')->distinct()->pluck('rank_revisions')->all());
        $this->disableRank($id, true, true)->assertConflict();
        $this->protectedUpdate('catalog_rank_masters', $id, ['status' => 'inactive', 'revision' => 2]);
        $this->mutate('', ['daily_limit' => 8] + $draft, 200, 'PUT');
        $this->save($path);
        self::assertSame(8, $this->detail()['daily_limit']);
        $this->act('reset');
        $this->disableRank($new, false, false)->assertOk();
    }

    private function inventoryRows(string $id, array $expected): void
    {
        $service = app(\App\Domain\Catalog\Services\V2CardInventoryService::class);
        $rows = $service->cards($this->context)['items'];
        $lines = explode("\n", trim(stream_get_contents($service->snapshotExport()['stream'])));
        foreach ([$rows, array_map(fn ($line) => json_decode($line, true, flags: JSON_THROW_ON_ERROR), $lines)] as $items) {
            self::assertSame($expected, collect($items)->whereStrict('external_id', $id)->pluck('allocation')->all());
        }
    }

    private function rejectedWrite(callable $write, string $message): void
    {
        try {
            DB::transaction($write);
            self::fail('Expected a database guard');
        } catch (\Illuminate\Database\QueryException $e) {
            self::assertSame('P0001', (string) $e->getCode());
            self::assertStringContainsString($message, $e->getMessage());
        }
    }

    public function test_invalid_legacy_prize_reservation_expires_only_under_current_lease(): void
    {
        $this->importOther($this->add(2000));
        $this->act('publish');
        $before = $this->detail()['current_id'];
        $live = $this->liveTiers();
        $this->save($this->add(1000));
        $this->reserve();
        $this->act('cancel');
        $this->bannerChange('archive')->assertOk();
        // Model a pending record from before the active-ID guard, without changing prize history.
        DB::table('game_schedules')->where('status', 'cancelled')->update(['status' => 'scheduled', 'reason' => null]);
        $old = $this->due();
        $worker = app(V2GameWorker::class);
        DB::table('game_schedules')->where('id', $old->id)->update(['lease_expires_at' => DB::raw('clock_timestamp()')]);
        self::assertFalse($worker->complete($old, true));
        $new = $worker->claim();
        self::assertFalse($worker->complete($old));
        self::assertNull(DB::table('game_schedules')->value('reason'));
        self::assertTrue($worker->complete($new));
        self::assertSame('invalid_prize', DB::table('game_schedules')->value('reason'));
        self::assertSame('expired', DB::table('game_schedules')->value('status'));
        self::assertSame($before, $this->detail()['current_id']);
        self::assertEquals($live, $this->liveTiers());
    }

    public function test_guards_on_direct_banner_links_identity_and_rank_revisions(): void
    {
        $service = app(V2ContentContactAdminService::class);
        $other = $service->uploadBannerAsset($this->context, $this->image(), (string) Str::uuid7());
        $service->createManagedBanner($this->context, ['asset_id' => $other['id'], 'exchange_only' => true,
            'external_id' => 'ALT'] + $this->bannerInput, (string) Str::uuid7());
        $this->save($this->add(1000));
        $this->reserve();
        $this->protectedUpdate('content_banners', $this->cardId(), ['external_id' => null]);
        $this->protectedUpdate('content_banners', $this->cardId(), ['status' => 'archived']);
        $link = DB::table('content_version_assets as a')->join('content_versions as v', 'v.id', '=', 'a.content_version_id')
            ->join('content_banners as b', 'b.id', '=', 'v.banner_id')->where('b.external_id', 'ALT')->first(['a.*']);
        $image = DB::table('catalog_presentation_assets')->where('public_id', $this->bannerInput['asset_id'])->value('id');
        $insert = fn () => DB::table('content_version_assets')->insert([
            'content_version_id' => $link->content_version_id, 'usage_type' => 'image',
            'presentation_asset_id' => $image, 'sort_order' => 1, 'created_at' => now(),
        ]);
        $this->rejectedWrite($insert, 'Game requires this physical image');
        $release = (array) DB::table('game_releases')->firstOrFail();
        $release['id'] = (string) Str::uuid7();
        $release['rank_revisions'] = json_encode(array_reverse(json_decode($release['rank_revisions'])));
        $this->rejectedWrite(fn () => DB::table('game_releases')->insert($release), 'Invalid game rank mapping');
        $this->act('cancel');
        $this->rejectedWrite($insert, 'Game requires this physical image');
        $this->rejectedWrite(fn () => DB::table('content_version_assets')->where('id', $link->id)
            ->update(['presentation_asset_id' => $image]), 'Game requires this physical image');
        $this->send(self::BANNERS, ['external_id' => 'PHYSICAL'] + $this->bannerInput)->assertCreated();
        // Changing B to physical and assigning X in the same mutation is safe.
        $this->classification(false, 'ALT', ['external_id' => 'ALT'] + $this->bannerInput)->assertOk();
    }

    public function test_two_connections_game_references_and_inventory(): void
    {
        if (DB::connection()->getDatabaseName() !== 'oripa_v2_mig126_review') {
            self::markTestSkipped('Commits fixture rows and requires an isolated review database.');
        }
        $this->save($this->add(1000));
        $rank = $this->settings['rank_ids'][0];
        DB::commit();
        $this->raceReference(function () use ($rank) {
            DB::table('catalog_rank_masters')->where('public_id', $rank)->lockForUpdate()->firstOrFail();
            $this->disableRank($rank, true, false)->assertConflict();
        }, fn () => $this->reserve());
        $this->revision = $this->detail()['revision'];
        $this->inventoryRows('CARD-001', [0]);
        $this->act('cancel');
        $this->raceReference(fn () => $this->act('publish'), fn () => $this->disableRank($rank, true, true)->assertConflict());
        $this->inventoryRows('CARD-001', [0]);
        $this->ordinaryCard();
        $this->inventoryRows('CARD-001', [3]);
        $ordinary = DB::table('catalog_prizes as p')->join('catalog_gachas as g', 'g.id', '=', 'p.gacha_id')
            ->where('g.gacha_type', 'standard')->where('p.external_id', 'CARD-001')->firstOrFail(['p.*']);
        $this->protectedUpdate('catalog_prizes', $ordinary->public_id, ['exchange_only' => true, 'revision' => $ordinary->revision + 1]);
        $copy = (array) $ordinary;
        unset($copy['id']);
        $insert = fn ($id) => DB::table('catalog_prizes')->insert([
            'external_id' => $id, 'exchange_only' => true, 'public_id' => (string) Str::uuid7(),
            'code' => 'copy_'.Str::random(12),
        ] + $copy);
        // Use a fresh card for each direction. No conflicting history is removed to prepare a case.
        foreach (['prize', 'image', 'rename', 'archive', 'publish-image'] as $op) {
            foreach ([false, true] as $gameFirst) {
                $id = 'RACE-'.strtoupper($op).(int) $gameFirst;
                $service = app(V2ContentContactAdminService::class);
                $image = $service->uploadBannerAsset($this->context, $this->image(), (string) Str::uuid7());
                $input = ['external_id' => $id, 'asset_id' => $image['id']] + $this->bannerInput;
                $created = $service->createManagedBanner($this->context, $input, (string) Str::uuid7());
                $url = self::BANNERS.'/'.$created['id'];
                $path = $this->add(2000);
                $file = $this->file("管理ID,交換ポイント,確率,原価\n{$id},100,100,1");
                $plan = $this->send($this->url.$path.'/preview', ['expected_revision' => $this->revision] + $file)->assertOk()->json();
                $this->mutate($path.'/import', $file + ['plan_checksum' => $plan['plan_checksum']]);
                $change = function () use ($gameFirst, $op, $input, $url, $insert, $id) {
                    if ($op === 'prize') {
                        if ($gameFirst) {
                            $this->rejectedWrite(fn () => $insert($id), 'Game prize cannot be exchange only');
                        } else {
                            $insert($id);
                        }
                        return;
                    }
                    $response = match ($op) {
                        'image', 'publish-image' => $this->send(self::BANNERS, ['exchange_only' => true, 'external_id' => 'ALIAS-'.$id] + $input),
                        'rename' => $this->send($url, ['external_id' => 'NEW-'.$id] + $input, 'PUT'),
                        'archive' => $this->send($url, [], 'DELETE'),
                    };
                    $gameFirst ? $response->assertConflict()->assertJsonPath('code', 'BANNER_CLASSIFICATION_IMMUTABLE')
                        : $response->assertSuccessful();
                };
                $old = $this->detail()['current_id'];
                if ($gameFirst && $op === 'publish-image') {
                    $this->raceReference(fn () => $this->act('publish'), $change);
                    self::assertNotSame($old, $this->detail()['current_id']);
                    self::assertCount(2, $this->liveTiers());
                    continue;
                }
                if ($gameFirst) {
                    $this->raceReference(fn () => $this->reserve(), $change);
                    self::assertNotNull($this->detail()['next_id']);
                    $this->act('cancel');
                    if ($op === 'image') {
                        $change();
                    }
                } else {
                    if ($op === 'image') {
                        $this->raceReference($change, fn () => $this->reserve(409));
                        $this->act('publish', 409);
                    } else {
                        $this->raceReference($change, fn () => $this->act('publish', 409));
                        $this->reserve(409);
                    }
                    self::assertNull($this->detail()['next_id']);
                }
                self::assertSame($old, $this->detail()['current_id']);
                self::assertCount(1, $this->liveTiers());
                $this->inventoryRows($id, $op === 'prize' && ! $gameFirst ? [] : [0]);
                $this->act('reset');
            }
        }
        $this->inventoryRows('CARD-001', [3]);
    }

    private function parentReferences(): array
    {
        $asset = app(V2ContentContactAdminService::class)->uploadBannerAsset($this->context, $this->image(), (string) Str::uuid7());
        $input = ['code' => 'only-game', 'slug' => 'only-game', 'name' => 'Only game', 'sort_order' => 1, 'is_visible' => true];
        $category = $this->send('/admin/api/v2/catalog/categories', $input + ['description' => null])->assertCreated()->json('data.id');
        $tag = $this->send('/admin/api/v2/catalog/tags', $input)->assertCreated()->json('data.id');
        $this->settings = ['presentation_asset_id' => $asset['id'], 'category_id' => $category, 'tag_ids' => [$tag]] + $this->settings;
        $this->mutate('', $this->settings, 200, 'PUT');

        return ['presentation-assets' => $asset['id'], 'categories' => $category, 'tags' => $tag];
    }

    private function hide(string $type, string $id, int $revision = 1, bool $visible = false)
    {
        $input = $type === 'presentation-assets' ? ['alt_text' => null, 'is_public' => $visible]
            : ['slug' => 'only-game', 'name' => 'Only game', 'sort_order' => 1, 'is_visible' => $visible]
                + ($type === 'categories' ? ['description' => null] : []);

        return $this->send('/admin/api/v2/catalog/'.$type.'/'.$id, ['expected_revision' => $revision] + $input, 'PUT');
    }

    public function test_invalid_parent_dependencies_block_both_paths(): void
    {
        $references = $this->parentReferences();
        $this->save($this->add(1000));
        foreach ($references as $type => $id) {
            $this->hide($type, $id)->assertOk();
            $label = ['presentation-assets' => 'サムネイル', 'categories' => 'カテゴリ', 'tags' => 'タグ'][$type];
            self::assertStringContainsString($label, implode(' ', $this->detail()['issues']));
            $this->act('publish', 409);
            $this->reserve(409);
            $this->hide($type, $id, 2, true)->assertOk();
        }
        self::assertNull($this->detail()['current_id']);
        $this->act('publish');
    }

    public function test_reserved_live_paused_parent_protects_its_masters(): void
    {
        $references = $this->parentReferences();
        $this->save($this->add(1000));
        $this->reserve();
        foreach (['scheduled', 'live', 'paused'] as $state) {
            if ($state === 'live') {
                self::assertTrue(app(V2GameWorker::class)->complete($this->due()));
                $this->revision = $this->detail()['revision'];
            } elseif ($state === 'paused') {
                $this->act('pause');
            }
            self::assertSame($state, $this->detail()['state']);
            foreach ($references as $type => $id) {
                $this->hide($type, $id)->assertConflict()->assertJsonPath('code', 'CATALOG_PUBLISHED_REFERENCE_CONFLICT');
                $this->send("/admin/api/v2/catalog/$type/$id/archive", ['expected_revision' => 1])->assertConflict();
                $this->protectedUpdate('catalog_'.str_replace('-', '_', $type), $id, [
                    ($type === 'presentation-assets' ? 'is_public' : 'is_visible') => false, 'revision' => 2,
                ]);
            }
        }
        $this->act('end');
        foreach ($references as $type => $id) {
            $this->hide($type, $id)->assertOk();
        }
    }

    public function test_thumbnail_cannot_be_hidden_through_the_effect_library(): void
    {
        $root = '/admin/api/v2/catalog/rank-effects';
        $input = ['title' => 'Thumbnail', 'asset_type' => 'image', 'is_active' => true];
        $asset = $this->send($root, $input + $this->image())->assertCreated()->json('data.id');
        $this->mutate('', ['presentation_asset_id' => $asset] + $this->settings, 200, 'PUT');
        $this->save($this->add(1000));
        $this->reserve();
        $this->send($root.'/'.$asset, ['expected_revision' => 1, 'is_active' => false] + $input, 'PUT')
            ->assertConflict()->assertJsonPath('code', 'CATALOG_PUBLISHED_REFERENCE_CONFLICT');
        $this->act('cancel');
        $this->send($root.'/'.$asset, ['expected_revision' => 1, 'is_active' => false] + $input, 'PUT')->assertOk();
        $this->act('publish', 409);
    }

    public function test_rank_usage_follows_each_version_of_the_same_card(): void
    {
        $this->save($path = $this->add(1000));
        $this->act('publish');
        $this->save($path, 1200);
        $this->act('publish');
        $original = DB::table('catalog_gacha_version_prizes')->whereNotNull('game_rank')->orderBy('id')
            ->get(['published_rank_revision_id', 'exchange_points', 'game_rank']);
        self::assertSame([6, 5], $original->pluck('game_rank')->all());
        self::assertSame([1199, 1200], $original->pluck('exchange_points')->all());
        $deactivate = function (string $id, bool $used) {
            $url = '/admin/api/v2/catalog/ranks/'.$id;
            $rank = $this->getJson($url)->assertOk()->json('data');
            self::assertSame($used, $rank['has_usage']);
            self::assertSame($used, $rank['used_by_published_gacha']);

            return $this->send($url, ['expected_revision' => $rank['revision'], 'rank_name' => $rank['rank_name'],
                'show_total_stock' => $rank['show_total_stock'], 'status' => 'inactive'], 'PUT');
        };
        $deactivate($this->settings['rank_ids'][0], true)->assertConflict()->assertJsonPath('code', 'CATALOG_RANK_IN_USE');
        foreach ([4, 5] as $n) {
            $id = $this->settings['rank_ids'][$n];
            $deactivate($id, true)->assertConflict()->assertJsonPath('code', 'CATALOG_RANK_IN_USE');
            $this->protectedUpdate('catalog_rank_masters', $id, ['status' => 'inactive', 'revision' => 2],
                $n === 4 ? 'Game prize rank cannot be made inactive' : 'Rank Masters with usage history cannot be made inactive');
        }
        $this->save($path, 1200);
        $this->mutate('', ['daily_limit' => 5] + $this->settings, 200, 'PUT');
        self::assertSame(5, $this->detail()['daily_limit']);
        self::assertEquals($original, DB::table('catalog_gacha_version_prizes')->whereNotNull('game_rank')->orderBy('id')
            ->limit(2)->get(['published_rank_revision_id', 'exchange_points', 'game_rank']));
        $unused = app(V2CatalogMasterMutationService::class)->createRankMaster($this->context, (string) Str::uuid7(), [
            'rank_name' => 'Other', 'lineup_image' => $this->image(), 'result_image' => $this->image(),
        ])['data']['id'];
        $deactivate($unused, false)->assertOk();
    }

    public function test_name_warnings_do_not_block_but_point_conflicts_do(): void
    {
        $path = $this->add(1000);
        $preview = function (string $path, ?string $name, int $points = 1199) {
            $file = $this->file('管理ID,交換ポイント,確率,原価'.($name === null ? '' : ',カード名')
                ."\nCARD-001,{$points},100,1".($name === null ? '' : ','.$name));
            $plan = $this->send($this->url.$path.'/preview', ['expected_revision' => $this->revision] + $file)
                ->assertOk()->assertJsonPath('errors', [])->assertJsonPath('rows.0.name', 'Library name')->json();

            return [$plan['warnings'], $file + ['plan_checksum' => $plan['plan_checksum']]];
        };
        foreach ([null, '', 'Library name'] as $name) {
            self::assertSame([], $preview($path, $name)[0]);
        }
        [$warnings, $input] = $preview($path, 'Other');
        self::assertCount(1, $warnings);
        self::assertStringContainsString('CARD_NAME_MISMATCH', $warnings[0]);
        self::assertStringContainsString('2行目', $warnings[0]);
        self::assertStringContainsString('CARD-001', $warnings[0]);
        self::assertSame($warnings, $this->mutate($path.'/import', $input)['data']['warnings']);
        $this->reserve();
        $this->act('cancel');
        $this->act('publish');
        $second = $this->add(2000);
        [$both, $conflict] = $preview($second, 'Other', 1200);
        self::assertCount(2, $both);
        $this->mutate($second.'/import', $conflict);
        $this->act('publish', 409);
        $this->reserve(409);
    }

    public function test_title_change_invalidates_preview_without_overwriting_corrections(): void
    {
        $this->save($path = $this->add(1000));
        $this->act('publish');
        $prizes = fn () => $this->url.$path.'/versions/'.$this->detail()['tiers'][0]['version_id'].'/prizes';
        $url = $prizes();
        $prize = $this->getJson($url)->assertOk()->json('prizes.0');
        $this->send($url.'/'.$prize['id'].'/display', [
            'expected_revision' => $prize['revision'], 'display_name' => 'Corrected',
        ], 'PATCH')->assertOk();
        $file = $this->file("管理ID,カード名,交換ポイント,確率,原価\nCARD-001,CSV name,1199,100,1");
        $plan = fn () => $this->send($this->url.$path.'/preview', ['expected_revision' => $this->revision] + $file)
            ->assertOk()->assertJsonPath('rows.0.grade_label', 'PSA10')->json();
        $before = $plan();
        $this->classification(false, 'CARD-001', ['title' => 'Renamed'] + $this->bannerInput)->assertOk();
        $this->mutate($path.'/import', ['plan_checksum' => $before['plan_checksum']] + $file, 409);
        $after = $plan();
        self::assertNotSame($before['plan_checksum'], $after['plan_checksum']);
        self::assertSame($before['warnings'], $after['warnings']);
        $this->mutate($path.'/import', ['plan_checksum' => $after['plan_checksum']] + $file);
        $this->getJson($prizes())->assertOk()->assertJsonPath('prizes.0.registered_name', 'Library name')
            ->assertJsonPath('prizes.0.display_name', 'Corrected')->assertJsonPath('prizes.0.grade_label', 'PSA10');
    }

    public function test_game_publication(): void
    {
        $this->getJson(self::ROOT)->assertOk()->assertJsonPath('builds.0.path', 'mine/2026-12-14.1');
        $this->act('publish', 409);
        $tier = $this->add(1000);
        $this->save($tier);
        $this->act('publish');
        $first = $this->detail();
        self::assertSame('live', $first['state']);
        $this->save($tier, 1200);
        $this->act('publish');
        $versions = DB::table('catalog_gacha_version_prizes')->whereNotNull('game_rank')->orderBy('id')->get();
        self::assertCount(1, $versions->pluck('prize_id')->unique());
        self::assertSame([1199, 1200], $versions->pluck('exchange_points')->all());
        self::assertSame([null, null], $versions->pluck('published_video_revision_id')->all());
        self::assertSame([6, 5], DB::table('catalog_gacha_version_prizes')->whereNotNull('game_rank')->orderBy('id')->pluck('game_rank')->all());
        DB::statement('SET CONSTRAINTS ALL IMMEDIATE');
    }

    private function due(): object
    {
        DB::table('game_schedules')->where('status', 'scheduled')
            ->update(['scheduled_at' => DB::raw("clock_timestamp()-interval '1 minute'")]);

        return app(V2GameWorker::class)->claim();
    }

    private function reserve(int $status = 200): void
    {
        $this->act('schedule', $status, ['scheduled_at' => now()->addHour()->toISOString()]);
    }

    public function test_nine_tiers_schedule_edit_current_and_stale_candidate(): void
    {
        foreach (range(1, 9) as $n) {
            $tiers[] = $tier = $this->add(1000 * $n, $n !== 2);
            $this->save($tier);
        }
        $this->act('publish');
        $before = $this->detail();
        self::assertFalse($before['tiers'][1]['available']);
        $this->mutate($tiers[1].'/remove', []);
        $new = $this->add(10500);
        $this->act('publish', 409);
        $this->reserve(409);
        $this->save($new);
        $this->reserve();
        $during = $this->detail();
        self::assertSame($before['current_id'], $during['current_id']);
        $this->act('publish', 409);
        $this->reserve(409);
        $this->save($new, 1200);
        $this->act('pause');
        $claim = $this->due();
        $this->act('cancel', 409);
        self::assertTrue(app(V2GameWorker::class)->complete($claim));
        $after = $this->detail();
        $this->revision = $after['revision'];
        self::assertSame('paused', $after['state']);
        self::assertSame($during['next_id'], $after['current_id']);
        self::assertSame($during['releases'], $after['releases']);
        self::assertCount(9, $after['releases'][0]['tiers']);
        self::assertNotSame($after['tiers'][8]['version_id'], $after['releases'][0]['tiers'][8]['version_id']);
        self::assertSame($before['releases'][0]['tiers'][1]['detail_id'], $after['releases'][1]['tiers'][1]['detail_id']);
        $this->act('publish', 409);
        $this->act('reset');
        $this->act('resume');
        $this->reserve();
        $claim = $this->due();
        $this->act('end');
        self::assertFalse(app(V2GameWorker::class)->complete($claim));
        $this->act('resume', 409);
        self::assertSame('ended', $this->detail()['state']);
        DB::statement('SET CONSTRAINTS ALL IMMEDIATE');
    }

    public function test_stopped_candidate_requires_an_explicit_build_choice(): void
    {
        $this->save($this->add(1000));
        $this->act('publish');
        $this->reserve();
        $before = $this->detail();
        $v2 = $this->build('second');
        $v3 = $this->build('third');
        $edit = fn (?string $id, int $limit, int $status = 200) => $this->mutate('',
            ['build_id' => $id, 'daily_limit' => $limit] + $this->settings, $status, 'PUT');
        $toggle = fn (int $revision, bool $enabled) => $this->send(self::REG.'/builds/'.$v2,
            ['expected_revision' => $revision, 'enabled' => $enabled], 'PUT')->assertOk();
        $edit($v2, 5);
        $toggle(1, false);
        $stopped = $this->detail();
        self::assertSame($v2, $stopped['build_id']);
        self::assertSame(5, $stopped['daily_limit']);
        self::assertSame('GAME_CONFLICT', $edit($v2, 12, 409)['code']);
        self::assertSame($stopped, $this->detail());
        $toggle(2, true);
        $edit($v2, 12);
        self::assertSame($v2, $this->detail()['build_id']);
        self::assertSame(12, $this->detail()['daily_limit']);
        $toggle(3, false);
        foreach ([null, $v3] as $choice) {
            $edit($choice, 12);
            $after = $this->detail();
            self::assertSame($choice, $after['build_id']);
            foreach (['current_id', 'next_id', 'releases'] as $key) {
                self::assertSame($before[$key], $after[$key]);
            }
        }
        $this->act('cancel');
        $this->act('switch', 422, ['build_id' => null]);
        $this->act('switch', 409, ['build_id' => $v2]);
        $this->confirmBuild($v3);
        $this->act('switch', 200, ['build_id' => $v3]);
    }

    public function test_build_only_switch_and_rollback_and_limit(): void
    {
        $build = $this->build('old.2');
        $this->save($this->add(1000, false));
        $this->act('publish');
        $this->mutate('', ['daily_limit' => 12] + $this->settings, 200, 'PUT');
        $this->confirmBuild($build);
        $this->act('switch', 200, ['build_id' => $build, 'scheduled_at' => now()->addHour()->toISOString()]);
        $this->act('switch', 409, ['build_id' => $build]);
        foreach ([$build, $this->settings['build_id']] as $id) {
            $this->send(self::REG.'/builds/'.$id, ['expected_revision' => 1, 'enabled' => false], 'PUT')->assertConflict();
        }
        $this->act('cancel');
        self::assertNull(app(V2GameWorker::class)->claim());
        $this->act('switch', 200, ['build_id' => $build]);
        $this->act('publish', 409);
        $this->confirmBuild($this->settings['build_id']);
        $this->act('switch', 200, ['build_id' => $this->settings['build_id']]);
        $after = $this->detail();
        self::assertSame(12, $after['daily_limit']);
        self::assertSame(1, count(array_unique(array_map(fn ($r) => $r['tiers'][0]['version_id'], $after['releases']))));
        self::assertSame(4, count(array_unique(array_map(fn ($r) => $r['tiers'][0]['detail_id'], $after['releases']))));
        self::assertTrue(DB::table('game_events')->where('detail', 'like', '%0 → 12')->exists());
        $this->send(self::REG.'/builds/'.$build, ['expected_revision' => 1, 'enabled' => false], 'PUT')->assertOk();
        $this->act('switch', 409, ['build_id' => $build]);
    }

    public function test_claim_expiry_and_reclaim_for_both_outcomes(): void
    {
        $this->save($this->add(1000));
        $this->act('schedule', 409, ['scheduled_at' => now()->subMinute()->toISOString()]);
        $this->reserve();
        $claim = $this->due();
        $worker = app(V2GameWorker::class);
        $lease = DB::table('game_schedules')->first();
        $valid = new \ReflectionMethod($worker, 'validLease');
        self::assertFalse($valid->invoke($worker, $lease, $lease->lease_expires_at));
        foreach (['clock_timestamp()', "clock_timestamp()-interval '1 hour'"] as $expiry) {
            DB::table('game_schedules')->update(['lease_expires_at' => DB::raw($expiry)]);
            self::assertFalse($worker->complete($claim));
            self::assertFalse($worker->complete($claim, true));
            self::assertSame('processing', DB::table('game_schedules')->value('status'));
        }
        $new = $worker->claim();
        self::assertNotSame($claim->token, $new->token);
        self::assertFalse($worker->complete($claim));
        self::assertFalse($worker->complete($claim, true));
        DB::table('game_parents')->update(['publish_end_at' => DB::raw('clock_timestamp()')]);
        DB::table('game_schedules')->update(['lease_expires_at' => DB::raw('clock_timestamp()')]);
        self::assertFalse($worker->complete($new));
        self::assertFalse($worker->complete($new, true));
        self::assertTrue($worker->complete($worker->claim()));
        self::assertSame('outside_period', DB::table('game_schedules')->value('reason'));
        self::assertSame('draft', $this->detail()['state']);
        self::assertNull($this->detail()['next_id']);
    }

    public function test_cross_tier_warnings_stale_preview_and_reconciliation(): void
    {
        $a = $this->add(1000);
        $b = $this->add(2000);
        $this->save($a, 100);
        $this->save($b, 100);
        $this->act('publish');
        $file = $this->file("管理ID,交換ポイント,確率,原価\nCARD-001,120,100,1");
        $plan = $this->send($this->url.$b.'/preview', $file + ['expected_revision' => $this->revision])->assertOk()->json();
        self::assertCount(1, $this->save($a, 120)['warnings']);
        $this->act('publish', 409);
        $this->reserve(409);
        $this->mutate($b.'/import', $file + ['plan_checksum' => $plan['plan_checksum']], 409);
        self::assertSame([], $this->save($b, 120)['warnings']);
        $this->act('publish');
    }

    public function test_all_catalog_tier_routes_are_guarded_and_display_corrections_are_scoped(): void
    {
        $path = $this->add(1000);
        $this->save($path);
        $this->act('publish');
        $tier = $this->detail()['tiers'][0];
        $root = $this->url.$path.'/versions/'.$tier['version_id'];
        $prize = $this->getJson($root.'/prizes')->assertOk()->json('prizes.0');
        $total = 0;
        foreach (app('router')->getRoutes() as $route) {
            if (! str_starts_with($route->uri(), 'admin/api/v2/catalog/gachas/{gachaId}')) {
                continue;
            }
            $url = strtr($route->uri(), ['{gachaId}' => $tier['id'], '{versionId}' => $tier['version_id'],
                '{prizeId}' => $prize['id'], '{probabilityVersionId}' => $tier['probability_id']]);
            $url = preg_replace('/\{[^}]+\}/', (string) Str::uuid7(), $url);
            $response = $this->send('/'.$url, [], $route->methods()[0]);
            self::assertSame(404, $response->status(), $url.' '.$response->json('code'));
            $response->assertJsonPath('code', str_contains($url, 'qa-guarantees') ? 'QA_GACHA_NOT_FOUND' : 'CATALOG_RESOURCE_NOT_FOUND');
            $total++;
        }
        self::assertGreaterThanOrEqual(60, $total);
        $identity = DB::table('catalog_gachas')->where('public_id', $tier['id'])->firstOrFail();
        $this->getJson('/admin/api/v2/catalog/gachas/'.$identity->public_code)
            ->assertNotFound()->assertJsonPath('code', 'CATALOG_RESOURCE_NOT_FOUND');
        $this->getJson('/api/v2/gachas/by-slug/'.$identity->slug)->assertNotFound()->assertJsonPath('code', 'CATALOG_NOT_FOUND');
        $this->getJson('/api/v2/gachas/'.$identity->public_code)->assertNotFound()->assertJsonPath('code', 'CATALOG_NOT_FOUND');
        $this->getJson('/admin/api/v2/catalog/gachas')->assertOk()->assertJsonMissing(['id' => $tier['id']]);
        $this->getJson('/api/v2/gachas')->assertOk()->assertJsonMissing(['id' => $tier['id']]);
        $this->getJson('/api/v2/gachas/'.$tier['id'])->assertNotFound();
        $this->send('/admin/api/v2/catalog/gacha-compositions', ['gacha_type' => 'game'] + $this->loginInput())
            ->assertUnprocessable()->assertJsonPath('code', 'CATALOG_MUTATION_INVALID');
        $url = $root.'/prizes/'.$prize['id'].'/display';
        $body = ['expected_revision' => 1, 'display_name' => str_repeat('名', 191)];
        $this->send($url, $body + ['cost_price' => 1], 'PATCH')->assertUnprocessable();
        $this->send($url, $body, 'PATCH')->assertOk()->assertJsonPath('data.grade_label', 'PSA10');
        $this->send($url, $body, 'PATCH')->assertConflict();
        $this->send(str_replace($tier['id'], (string) Str::uuid7(), $url), $body, 'PATCH')->assertNotFound();
        $csv = $this->file("管理ID,グレード\nCARD-001,");
        $plan = $this->send($root.'/display-corrections/preview', $csv)->assertOk()->json();
        $this->send($root.'/display-corrections/apply', $csv + ['plan_checksum' => $plan['plan_checksum']])->assertOk();
        $this->getJson($root.'/prizes')->assertJsonPath('prizes.0.grade_label', null)
            ->assertJsonPath('prizes.0.display_name', $body['display_name'])->assertJsonPath('prizes.0.exchange_points', 1199);
        $cards = app(\App\Domain\Catalog\Services\V2CardInventoryService::class)->cards($this->context);
        self::assertNotEmpty($cards);
    }

    public function test_draw_and_admin_qa_use_the_same_barrier(): void
    {
        $this->save($this->add(1000));
        $this->act('publish');
        $id = $this->detail()['tiers'][0]['id'];
        $user = Fixtures\SmsVerifiedUser::create([
            'email_display' => 'draw@example.test', 'email_normalized' => 'draw@example.test', 'email_verified_at' => now(),
            'password_hash' => app(V2PasswordPolicy::class)->hash('test user password'),
            'state' => \App\Domain\Identity\Enums\V2UserState::Active,
        ]);
        $command = new \App\Domain\QaDraw\ValueObjects\V2AdminQaDrawCommand(
            $this->context, (string) Str::uuid7(), 1, (string) Str::uuid7(), 1);
        try {
            app(\App\Domain\Draw\Services\V2DrawService::class)->create($user, $id, 1, 'test-game-qa-draw', (string) Str::uuid7(), $command);
            self::fail('QA accepted a game tier');
        } catch (\App\Domain\Draw\Exceptions\V2DrawException $e) {
            self::assertSame('GACHA_NOT_DRAWABLE', $e->errorCode);
        }
        \Illuminate\Support\Facades\Auth::forgetGuards();
        config(['v2_identity.origins.user' => 'https://storefront.example.test']);
        \Illuminate\Support\Facades\Auth::guard('v2_user')->setUser($user);
        $this->withUnencryptedCookie('__Host-oripa_admin_session', '')->withUnencryptedCookie('__Host-oripa_admin_xsrf', '')
            ->withUnencryptedCookie('__Host-oripa_user_xsrf', str_repeat('a', 64))
            ->withHeader('Origin', 'https://storefront.example.test');
        $this->getJson('/api/v2/login-gachas')->assertOk()->assertJsonMissing(['id' => $id]);
        $this->flushHeaders();
        \Illuminate\Support\Facades\Auth::guard('v2_user')->setUser($user);
        $this->getJson('/api/v2/login-gachas/'.$id)->assertNotFound()->assertJsonPath('code', 'CATALOG_NOT_FOUND');
        $this->withHeaders(['X-XSRF-TOKEN' => str_repeat('a', 64), 'Origin' => 'https://storefront.example.test', 'Sec-Fetch-Site' => 'same-origin']);
        $this->send('/api/v2/gachas/'.$id.'/draws', ['draw_count' => 1])->assertConflict()->assertJsonPath('code', 'GACHA_NOT_DRAWABLE');
        self::assertSame(0, DB::table('draw_requests')->count());
    }

    public function test_csv_boundaries_and_exact_return(): void
    {
        $tier = $this->add(1000);
        $preview = fn ($csv) => $this->send($this->url.$tier.'/preview', ['expected_revision' => $this->revision]
            + $this->file($csv))->assertOk()->json();
        $header = "管理ID,交換ポイント,原価,確率\n";
        foreach (['0','99.9999999999','100.0000000001','0.00000000001'] as $rate) {
            self::assertNotEmpty($preview($header."CARD-001,1000,1,$rate")['errors']);
        }
        foreach (['ランク','発送のみ','交換専用','別列'] as $column) {
            self::assertNotEmpty($preview($column.','.$header.'1,CARD-001,1000,1,100')['error_csv_base64']);
        }
        self::assertNotEmpty($preview($header."CARD-001,1,1,50\nCARD-001,2,2,50")['errors']);
        self::assertNotEmpty($preview($header.'UNKNOWN,1,1,100')['errors']);
        self::assertNotEmpty($preview(str_repeat('x', 1048577))['errors']);
        foreach ([[50000,1000,1],[49999,1000,2],[1200,1000,5],[1199,1000,6],[1201,1001,6],[1202,1001,5]] as [$points,$price,$rank]) {
            self::assertSame($rank, V2GameCsv::rank($points, $price));
        }
        $service = app(V2ContentContactAdminService::class);
        $service->createManagedBanner($this->context, ['external_id' => 'B'] + $this->bannerInput, (string) Str::uuid7());
        $plan = $preview("\xEF\xBB\xBF".$header."CARD-001,900,0,20.0008443400\nB,1000,0,79.9991556600");
        self::assertSame([], $plan['errors']);
        self::assertSame('97.999915566', $plan['return_exact']);
        self::assertSame('98.00', $plan['return_percent']);
        $service->createManagedBanner($this->context, ['external_id' => 'C', 'exchange_only' => true] + $this->bannerInput, (string) Str::uuid7());
        self::assertNotEmpty($preview($header.'C,1,1,100')['errors']);
    }

    public function test_200_rows_and_201_rejection(): void
    {
        $tier = $this->add(1000);
        $csv = "管理ID,交換ポイント,原価,確率\n";
        foreach (range(1, 200) as $i) {
            app(V2ContentContactAdminService::class)->createManagedBanner($this->context,
                ['external_id' => 'C'.$i] + $this->bannerInput, (string) Str::uuid7());
            $csv .= "C$i,2147483647,0,0.5\n";
        }
        $preview = fn ($text) => $this->send($this->url.$tier.'/preview', ['expected_revision' => $this->revision]
            + $this->file($text))->assertOk()->json();
        $plan = $preview($csv);
        self::assertSame([], $plan['errors']);
        self::assertCount(200, $plan['rows']);
        self::assertNotEmpty($preview($csv.'B,0,0,1')['errors']);
        $this->mutate($tier.'/import', $this->file($csv) + ['plan_checksum' => $plan['plan_checksum']]);
        $this->act('publish');
    }

    public function test_twenty_and_twenty_one_and_disabled_tiers(): void
    {
        foreach (range(1, 20) as $n) {
            $this->save($this->add($n, false));
        }
        $this->act('publish');
        $user = $this->member();
        $session = $this->callGame($user, 'session');
        self::assertSame('sale', $session['mode']);
        self::assertSame('paused', $session['publicState']);
        self::assertCount(20, $session['bets']);
        self::assertFalse($session['bets']->contains('available', true));
        self::assertSame('BET_UNAVAILABLE', $this->spin($user, 'stopped1', 5)['code']);
        $this->save($this->add(21));
        $this->act('publish', 409);
        $this->reserve(409);
        self::assertSame(20, DB::table('game_details')->count());
        self::assertFalse(DB::table('game_details')->where('available', true)->exists());
    }

    public function test_strict_input_permissions_and_idempotency(): void
    {
        $this->send(self::REG.'/builds', ['game_id' => 'invalid', 'version' => 'v1',
            'interface_versions' => [1], 'memo' => null])->assertUnprocessable();
        $this->send(self::REG.'/builds', ['game_id' => $this->game, 'version' => '2026-12-14.1',
            'interface_versions' => [1], 'memo' => null])->assertConflict();
        foreach (['.', '..', 'a/b', str_repeat('a', 33), 'a%2fb'] as $version) {
            $this->send(self::REG.'/builds', ['game_id' => $this->game, 'version' => $version,
                'interface_versions' => [1], 'memo' => null])->assertUnprocessable();
        }
        foreach ([['1'], [0], [1, 1], []] as $versions) {
            $this->send(self::REG.'/builds', ['game_id' => $this->game, 'version' => 'valid',
                'interface_versions' => $versions, 'memo' => null])->assertUnprocessable();
        }
        $this->send(self::REG.'/games', ['key' => 'mine', 'name' => 'Test'])->assertConflict();
        $this->mutate('', ['daily_limit' => -1] + $this->settings, 422, 'PUT');
        $this->mutate('/tiers', ['price_points' => 100, 'sort_order' => 1, 'available' => true, 'purchase_right_unit_amount' => 500], 422);
        $body = ['expected_revision' => 1, 'price_points' => 1, 'sort_order' => 1, 'available' => true];
        $this->send($this->url.'/tiers', $body)->assertOk();
        $this->postJson($this->url.'/tiers', $body)->assertOk()->assertJsonPath('idempotent_replay', true);
        self::assertSame(1, DB::table('game_candidates')->count());
        $this->withHeader('X-XSRF-TOKEN', 'bad')->postJson($this->url.'/tiers', $body)->assertForbidden();
        DB::table('admins')->where('id', $this->context->adminId)->update(['role' => 'operator']);
        $this->getJson(self::ROOT)->assertForbidden();
    }

    public function test_database_guards_and_failed_release_roll_back(): void
    {
        $this->save($this->add(1000));
        $id = DB::table('game_candidates')->value('version_id');
        $other = $this->send(self::ROOT, $this->settings)->assertOk()->json('data.id');
        $reject = function (callable $operation) {
            try {
                DB::transaction($operation);
                self::fail('Constraint was bypassed');
            } catch (\Illuminate\Database\QueryException $error) {
                self::assertContains((string) $error->getCode(), ['23514', 'P0001', '23503']);
            }
        };
        foreach ([null, $other] as $parent) {
            $reject(fn () => DB::table('catalog_gachas')->where('gacha_type', 'game')->update(['game_parent_id' => $parent, 'revision' => 2]));
        }
        foreach (['daily_draw_limit' => 1, 'price_points' => 0, 'total_count' => 1, 'allowed_draw_counts' => '[1,5]',
            'purchase_right_unit_amount' => 500] as $key => $value) {
            $reject(fn () => DB::table('catalog_gacha_versions')->where('id', $id)->update([$key => $value, 'revision' => 2]));
        }
        $reject(fn () => DB::table('game_builds')->update(['version' => 'other']));
        $pid = DB::table('game_sets')->value('probability_id');
        $sid = DB::table('catalog_probability_stages')->where('probability_version_id', $pid)->value('id');
        $reject(fn () => DB::table('catalog_probability_entries')->where('probability_stage_id', $sid)->update(['rate_units' => 0]));
        $reject(function () use ($pid, $sid) {
            DB::table('catalog_probability_entries')->where('probability_stage_id', $sid)->update(['rate_units' => 1]);
            DB::table('catalog_probability_versions')->where('id', $pid)->update(['status' => 'published','revision' => 2]);
        });
        $this->act('publish');
        $reject(fn () => DB::table('game_details')->update(['available' => false]));
        $reject(fn () => DB::table('catalog_gacha_version_prizes')->where('gacha_version_id', $id)->update(['exchange_points' => 1200]));
        self::assertTrue(DB::table('game_details')->value('available'));
    }

    public function test_wrong_expected_release_and_period_and_job_command(): void
    {
        $this->save($this->add(1000));
        $this->act('publish');
        $before = $this->detail()['current_id'];
        $this->mutate('', ['publish_end_at' => now()->addMinutes(30)->toISOString()] + $this->settings, 200, 'PUT');
        $this->reserve(409);
        $this->mutate('', $this->settings, 200, 'PUT');
        $this->reserve();
        DB::table('game_schedules')->update(['expected_id' => null, 'scheduled_at' => DB::raw('clock_timestamp()')]);
        $this->artisan('v2:game-gachas:publish')->assertSuccessful();
        self::assertSame('stale', DB::table('game_schedules')->value('reason'));
        self::assertSame($before, $this->detail()['current_id']);
        self::assertTrue(DB::table('game_events')->where('action', 'expired')->exists());
    }

    // The second backend must actually wait for this transaction, then recheck its result.
    private function raceReference(callable $first, callable $second, bool $expire = false): void
    {
        [$parent, $child] = stream_socket_pair(STREAM_PF_UNIX, STREAM_SOCK_STREAM, STREAM_IPPROTO_IP);
        DB::disconnect();
        $pid = pcntl_fork();
        self::assertNotSame(-1, $pid);
        if ($pid === 0) {
            fclose($parent);
            if (fread($child, 1) !== '1') {
                exit(1);
            }
            DB::reconnect();
            DB::statement("SET lock_timeout = '15s'");
            fwrite($child, DB::scalar('SELECT pg_backend_pid()')."\n");
            try {
                $second();
                fwrite($child, 'ok');
            } catch (\Throwable $error) {
                fwrite($child, $error::class.' '.$error->getCode());
            }
            DB::disconnect();
            fclose($child);
            exit(0);
        }
        fclose($child);
        DB::reconnect();
        try {
            DB::transaction(function () use ($first, $parent, $expire) {
                $first();
                fwrite($parent, '1');
                $backend = (int) fgets($parent);
                for ($attempt = 0; $attempt < 200; $attempt++) {
                    if (DB::scalar('SELECT pg_backend_pid() = ANY(pg_blocking_pids(?))', [$backend])) {
                        if ($expire) {
                            $remaining = DB::scalar("SELECT extract(epoch FROM lease_expires_at-clock_timestamp())
                                FROM game_schedules WHERE status='processing'");
                            self::assertGreaterThan(0, $remaining);
                            DB::select('SELECT pg_sleep(?)', [$remaining + 0.05]);
                        }
                        return;
                    }
                    usleep(20000);
                }
                self::fail('Expected a row lock on the shared reference');
            });
            self::assertSame('ok', stream_get_contents($parent));
        } finally {
            fclose($parent);
            pcntl_waitpid($pid, $status);
        }
        self::assertTrue(pcntl_wifexited($status));
        self::assertSame(0, pcntl_wexitstatus($status));
    }

    public function test_worker_rechecks_parent_references_before_switching(): void
    {
        $this->save($this->add(1000));
        $this->act('publish');
        $current = $this->detail()['current_id'];
        $this->save($this->add(2000));
        $this->reserve();
        $claim = $this->due();
        // Reproduce a legacy association pointing at a previously hidden asset.
        $hidden = app(V2ContentContactAdminService::class)->uploadBannerAsset($this->context, $this->image(), (string) Str::uuid7());
        $this->hide('presentation-assets', $hidden['id'])->assertOk();
        DB::table('game_parents')->update(['presentation_asset_id' => $hidden['id']]);
        $worker = app(V2GameWorker::class);
        DB::table('game_schedules')->update(['lease_expires_at' => DB::raw('clock_timestamp()')]);
        self::assertFalse($worker->complete($claim));
        self::assertFalse($worker->complete($claim, true));
        self::assertNull(DB::table('game_schedules')->value('reason'));
        $new = $worker->claim();
        self::assertFalse($worker->complete($claim));
        self::assertTrue($worker->complete($new));
        self::assertSame('invalid_thumbnail', DB::table('game_schedules')->value('reason'));
        self::assertSame('expired', DB::table('game_schedules')->value('status'));
        self::assertSame($current, $this->detail()['current_id']);
        self::assertSame(1, DB::table('gacha_draw_states')->where('status', 'selling')->whereIn('gacha_id',
            DB::table('catalog_gachas')->where('gacha_type', 'game')->select('id'))->count());
    }

    public function test_two_connections_switch_build_fence_and_inventory_snapshot(): void
    {
        if (DB::connection()->getDatabaseName() !== 'oripa_v2_mig126_games') {
            self::markTestSkipped('Requires an empty isolated game concurrency database, commits fixture transactions.');
        }
        $g = $this->send('/admin/api/v2/catalog/gacha-compositions', $this->loginInput())->assertCreated()->json('data');
        $this->send('/admin/api/v2/catalog/gachas/'.$g['id'].'/versions/'.$g['current_version']['id'].'/publish', [
            'expected_revision' => $g['current_version']['revision'], 'expected_gacha_revision' => $g['revision'],
        ])->assertOk();
        $build = $this->build('v2');
        $refs = $this->parentReferences();
        DB::commit();
        $inventory = app(\App\Domain\Catalog\Services\V2CardInventoryService::class);
        $before = $inventory->cards($this->context);
        $snapshot = fn () => stream_get_contents($inventory->snapshotExport()['stream']);
        $export = $snapshot();
        self::assertNotEmpty($export);
        foreach (range(1, 9) as $n) {
            $tiers[] = $path = $this->add($n * 1000);
            $this->save($path);
        }
        $banner = DB::table('content_banners')->where('external_id', 'CARD-001')->value('public_id');
        $this->raceReference(
            fn () => $this->hide('categories', $refs['categories'])->assertOk(),
            fn () => $this->act('publish', 409)
        );
        self::assertNull($this->detail()['current_id']);
        $this->hide('categories', $refs['categories'], 2, true)->assertOk();
        $this->raceReference(
            fn () => $this->act('publish'),
            fn () => $this->protectedUpdate('content_banners', $banner, ['exchange_only' => true])
        );
        self::assertSame($before['items'], $inventory->cards($this->context)['items']);
        self::assertSame($export, $snapshot());
        $this->mutate($tiers[0].'/remove', []);
        $this->save($this->add(10000));
        $this->confirmBuild($build);
        $this->mutate('', ['build_id' => $build] + $this->settings, 200, 'PUT');
        $default = DB::getDefaultConnection();
        config(['database.connections.game_observer' => config('database.connections.'.$default)]);
        $reader = DB::connection('game_observer');
        $reader->statement("SET lock_timeout = '150ms'");
        $prices = fn () => $reader->table('game_parents as p')->join('game_details as d', 'd.release_id', '=', 'p.current_id')
            ->orderBy('price_points')->pluck('price_points')->all();
        DB::beginTransaction();
        $this->act('publish');
        self::assertSame(range(1000, 9000, 1000), $prices());
        foreach ([
            ['catalog_categories', $refs['categories']], ['catalog_tags', $refs['tags']],
            ['catalog_presentation_assets', $refs['presentation-assets']], ['content_banners', $banner],
            ['catalog_rank_masters', $this->settings['rank_ids'][5]],
        ] as [$table, $id]) {
            try {
                $reader->transaction(fn () => $reader->table($table)->where('public_id', $id)->lockForUpdate()->firstOrFail());
                self::fail("Unprotected publication reference $table");
            } catch (\Illuminate\Database\QueryException $e) {
                self::assertSame('55P03', (string) $e->getCode());
            }
        }
        try {
            DB::setDefaultConnection('game_observer');
            $reader->transaction(fn () => app(\App\Domain\Catalog\Services\V2GameCatalog::class)->write(
                'Enable', ['build_id' => $build], ['expected_revision' => 1, 'enabled' => false], Admin::query()->firstOrFail()
            ));
            self::fail('The pending publication must hold the build lock.');
        } catch (\Illuminate\Database\QueryException $e) {
            self::assertSame('55P03', (string) $e->getCode());
        } finally {
            DB::setDefaultConnection($default);
        }
        DB::commit();
        self::assertSame(range(2000, 10000, 1000), $prices());
        $this->send(self::REG.'/builds/'.$build, ['expected_revision' => 1, 'enabled' => false], 'PUT')->assertConflict();
        self::assertSame($export, $snapshot());
        DB::disconnect('game_observer');
        $this->classification(true)->assertConflict();
        $this->getJson('/admin/api/v2/inventory/cards/CARD-001')->assertOk();
        $csv = fopen('php://temp', 'w+b');
        $rows = array_map(fn ($row) => json_decode($row, true, flags: JSON_THROW_ON_ERROR), explode("\n", trim($snapshot())));
        app(\App\Domain\Reporting\Services\V2CsvWriter::class)->write($csv, ['external_id', 'allocation'], $rows);
        rewind($csv);
        self::assertStringContainsString("CARD-001,0\n", stream_get_contents($csv));
        fclose($csv);

        $this->reserve(409);
        $this->confirmBuild($build);
        $this->reserve();
        $claim = $this->due();
        $current = $this->detail()['current_id'];
        DB::table('game_schedules')->where('id', $claim->id)->update([
            'lease_expires_at' => DB::raw("clock_timestamp()+interval '2 seconds'"),
        ]);
        $this->raceReference(
            fn () => DB::table('catalog_tags')->where('public_id', $refs['tags'])->lockForUpdate()->firstOrFail(),
            fn () => self::assertFalse(app(V2GameWorker::class)->complete($claim)),
            true
        );
        self::assertSame('processing', DB::table('game_schedules')->where('id', $claim->id)->value('status'));
        self::assertSame($current, $this->detail()['current_id']);
    }

    private function loginInput(): array
    {
        $rankId = DB::table('catalog_rank_masters')->orderBy('id')->value('public_id');
        $prize = ['name' => 'Login prize', 'presentation_asset_id' => '0198a001-0000-7000-8000-000000000007',
            'rank_id' => $rankId, 'exchange_points' => 10, 'cost_price' => 0, 'initial_inventory' => 3,
            'shipping_only' => false, 'percentage' => '0.0000000001'];

        return [
            'gacha_type' => 'login_daily', 'title' => 'Login fixture', 'description' => null, 'notices' => null,
            'presentation_asset_id' => '0198a001-0000-7000-8000-000000000005',
            'price_points' => 0, 'minimum_exchange_points' => 10,
            'publish_start_at' => '2026-07-01T00:00:00Z', 'publish_end_at' => null,
            'category_id' => null, 'tag_ids' => [], 'total_count' => null, 'daily_draw_limit' => 1,
            'audience_code' => 'all_users', 'first_time_eligible_days' => 7, 'allowed_draw_counts' => [1],
            'ranks' => [['rank_id' => $rankId, 'rank_revision_number' => null, 'video_asset_id' => '0198a001-0000-7000-8000-000000000006']],
            'prizes' => [$prize, [...$prize, 'name' => 'Second prize', 'percentage' => '99.9999999999']],
        ];
    }


    public function test_mid_activation_error_cannot_partially_change_the_live_release(): void
    {
        foreach (range(1, 9) as $n) {
            $tiers[] = $path = $this->add($n * 1000);
            $this->save($path);
        }
        $this->act('publish');
        $current = $this->detail()['current_id'];
        $this->save($tiers[0]);
        $this->save($tiers[8]);
        $this->reserve();
        $claim = $this->due();
        $states = DB::table('gacha_draw_states')->orderBy('id')->get()->toJson();
        $seen = 0;
        DB::listen(function ($event) use (&$seen) {
            if (str_starts_with($event->sql, 'insert into "gacha_draw_states"') && ++$seen === 1) {
                throw new \RuntimeException('Injected mid-switch failure');
            }
        });
        try {
            app(V2GameWorker::class)->complete($claim);
            self::fail('The injected failure was ignored.');
        } catch (\RuntimeException $error) {
            self::assertSame('Injected mid-switch failure', $error->getMessage());
        }
        self::assertSame($states, DB::table('gacha_draw_states')->orderBy('id')->get()->toJson());
        self::assertTrue(app(V2GameWorker::class)->complete($claim, true));
        self::assertSame('execution_failed', DB::table('game_schedules')->value('reason'));
        self::assertSame($current, $this->detail()['current_id']);
    }

    private function image(): array
    {
        return ['file_name' => 'sample.png', 'mime_type' => 'image/png', 'content_base64' => 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII='];
    }

    private function context(): V2AdminAuthorizationContext
    {
        $admin = Admin::query()->create(['email_display' => 'import@example.test', 'email_normalized' => 'import@example.test',
            'email_verified_at' => now(), 'password_hash' => app(V2PasswordPolicy::class)->hash('valid password'),
            'role' => V2AdminRole::Owner, 'state' => V2AdminState::Active]);
        $sessions = app(\App\Domain\Identity\Services\V2SessionPolicy::class);
        $this->sessionToken = $sessions->issueOpaqueSessionId();
        $hash = $sessions->hashSessionId($this->sessionToken);
        DB::table('admin_sessions')->insert(['session_id_hash' => $hash, 'admin_id' => $admin->id, 'mfa_verified_at' => now(),
            'requires_mfa_enrollment' => false, 'created_at' => now()->subHour(), 'last_activity_at' => now(),
            'idle_expires_at' => now()->addMinutes(15), 'absolute_expires_at' => now()->addHours(7), 'revoked_at' => null]);
        return new V2AdminAuthorizationContext((int) $admin->id, $admin->public_id, $admin->role, $hash,
            app(\App\Domain\Audit\V2\Services\V2AuditHasher::class)->correlation($hash), (string) Str::uuid7());
    }
}
