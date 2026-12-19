<?php

use App\Domain\Payment\V2\Services\V2FincodeReconciliationService;
use App\Domain\Point\Services\PointExpirationService;
use Illuminate\Support\Facades\Artisan;
use Illuminate\Support\Facades\Schedule;

Artisan::command('v2:line:import-environment', function (): int {
    try {
        app(\App\Domain\Line\Services\V2LineConfiguration::class)->importEnvironment();
        $this->info('LINE configuration import completed. Existing stored values were preserved.');
        return 0;
    } catch (\Throwable) {
        $this->error('LINE configuration import failed. Check schema readiness.');
        return 1;
    }
})->purpose('Import initial LINE credentials without activation; requires separately approved runtime migration.');

Artisan::command('v2:paidy:work {--limit=20}', function (): int {
    if (config('v2_paidy.worker_enabled') !== true) {
        $this->error('Paidy worker is disabled.');
        return 1;
    }
    $limit = filter_var($this->option('limit'), FILTER_VALIDATE_INT);
    if ($limit === false || $limit < 1 || $limit > 100) return 1;
    $this->info('Paidy reconciliation jobs processed: '.app(\App\Domain\Payment\V2\Services\V2PaidyReconciliationService::class)->work($limit));
    return 0;
});

if (config('v2_paidy.worker_enabled') === true) {
    Schedule::command('v2:paidy:work')->everyMinute()->withoutOverlapping();
}

Artisan::command('v2:stripe:work {--limit=20}', function (): int {
    $limit = filter_var($this->option('limit'), FILTER_VALIDATE_INT);
    if (config('v2_stripe.worker_enabled') !== true || ! $limit || $limit < 1 || $limit > 100) return 1;
    app(\App\Domain\Payment\V2\Services\V2StripeWorker::class)->work($limit);
    return 0;
});
Artisan::command('v2:stripe:reconcile', function (): int {
    if (config('v2_stripe.worker_enabled') !== true) return 1;
    app(\App\Domain\Payment\V2\Services\V2StripeWorker::class)->reconcile();
    return 0;
});
if (config('v2_stripe.worker_enabled') === true) {
    Schedule::command('v2:stripe:work')->everyMinute()->withoutOverlapping();
    Schedule::command('v2:stripe:reconcile')->everyFiveMinutes()->withoutOverlapping();
}

Artisan::command('v2:univapay:work {--limit=20}', function (): int {
    if (config('v2_univapay.worker_enabled') !== true) return 1;
    $this->info('Processed receipts: '.app(\App\Domain\Payment\V2\Services\V2UnivapayWebhookService::class)->work((int) $this->option('limit')));
    return 0;
});
Artisan::command('v2:univapay:reconcile {--limit=100}', function (): int {
    if (config('v2_univapay.worker_enabled') !== true) return 1;
    $this->info('Reconciled payments: '.app(\App\Domain\Payment\V2\Services\V2UnivapayPaymentService::class)->reconcileDue((int) $this->option('limit')));
    return 0;
});
if (config('v2_univapay.worker_enabled') === true) {
    Schedule::command('v2:univapay:work')->everyMinute()->withoutOverlapping();
    Schedule::command('v2:univapay:reconcile')->everyFiveMinutes()->withoutOverlapping();
}

Artisan::command('v2:payment-progress:purge', function (): void {
    $this->info('Expired payment progress events purged: '.app(\App\Domain\Payment\V2\Services\V2PaymentProgressService::class)->purge());
});

if (config('v2_payment.progress_purge_enabled') === true) {
    Schedule::command('v2:payment-progress:purge')->daily()->withoutOverlapping();
}

Artisan::command('points:expire {--limit=1000}', function (PointExpirationService $service): int {
    $result = $service->expire((int) $this->option('limit'));

    $this->info(sprintf(
        'Expired %d point lots / %d points.',
        $result['expired_lot_count'],
        $result['expired_point_amount'],
    ));

    return 0;
})->purpose('Expire free point lots whose expiration time has passed.');

Artisan::command('v2:fincode:reconcile-due {--limit=100}', function (V2FincodeReconciliationService $service): int {
    $result = $service->reconcileDue((int) $this->option('limit'));
    $this->info(sprintf(
        'Reconciled %d/%d due fincode payments; %d failed.',
        $result['processed'],
        $result['selected'],
        $result['failed'],
    ));

    return $result['failed'] === 0 ? 0 : 1;
})->purpose('Reconcile due fincode Konbini and Virtual Account payments.');

Artisan::command('v2:fincode:reconcile-card-registrations {--limit=100}', function (V2FincodeReconciliationService $service): int {
    $result = $service->reconcileCardRegistrations((int) $this->option('limit'));
    $this->info(sprintf(
        'Reconciled %d/%d fincode card registrations; %d expired and %d failed.',
        $result['processed'],
        $result['selected'],
        $result['expired'],
        $result['failed'],
    ));

    return $result['failed'] === 0 ? 0 : 1;
})->purpose('Reconcile canonical fincode 3DS2 card registrations.');

Schedule::command('points:expire')->hourly()->withoutOverlapping();
Schedule::command('v2:fincode:reconcile-due')->everyFiveMinutes()->withoutOverlapping();
Schedule::command('v2:fincode:reconcile-card-registrations')->everyFiveMinutes()->withoutOverlapping();
Schedule::command('points:snapshot-balances')
    ->dailyAt('00:10')
    ->timezone(config('app.timezone', 'Asia/Tokyo'))
    ->withoutOverlapping();
Schedule::command('v2:points:snapshot-previous-day')
    ->dailyAt('00:20')
    ->timezone('Asia/Tokyo')
    ->withoutOverlapping();
Schedule::command('v2:reporting:work-exports --worker=scheduler --limit=5')
    ->everyMinute()
    ->withoutOverlapping();
Schedule::command('admin:daily-sales-report')
    ->dailyAt('10:00')
    ->timezone(config('services.discord.daily_report_timezone', config('app.timezone', 'Asia/Tokyo')))
    ->withoutOverlapping();

Artisan::command('v2:prizes:auto-exchange-expired {--limit=1000}', function (): int {
    $limit = filter_var($this->option('limit'), FILTER_VALIDATE_INT, ['options' => ['min_range' => 1, 'max_range' => 1000]]);
    if ($limit === false) return 2;
    $result = app(\App\Domain\PrizeShipping\Services\V2PrizeShippingService::class)->autoExchangeExpired($limit);
    $this->info(sprintf('Processed %d; failed %d.', $result['processed'], $result['failed']));
    return $result['failed'] === 0 ? 0 : 1;
});
if (config('v2_prize_shipping.seven_day_auto_convert_enabled') === true) {
    Schedule::command('v2:prizes:auto-exchange-expired')->everyFiveMinutes()->withoutOverlapping();
}

Artisan::command('v2:game-gachas:rebuild-returns', function (): void {
    foreach (\Illuminate\Support\Facades\DB::table('game_parents')->orderBy('id')->pluck('id') as $parent) {
        \Illuminate\Support\Facades\DB::select('SELECT game_rebuild_returns(?)', [$parent]);
    }
});

Artisan::command('v2:game-gachas:purge', function (): void {
    while (\App\Domain\Catalog\Services\V2GameProbe::purge() === 500) {
        // Release the key locks between batches.
    }
});

Artisan::command('v2:game-gachas:publish', function (): void {
    app(\App\Domain\Catalog\Services\V2GameWorker::class)->run();
});
