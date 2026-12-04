<?php

namespace Tests\V2;

use Illuminate\Support\Facades\Artisan;
use Tests\TestCase;

final class LineFriendIdBackfillTest extends TestCase
{
    public function test_bulk_follower_acquisition_is_unavailable(): void
    {
        self::assertArrayNotHasKey('v2:line:backfill-friend-ids', Artisan::all());
    }
}
