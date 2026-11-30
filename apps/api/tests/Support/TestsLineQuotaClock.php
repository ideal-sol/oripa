<?php

namespace Tests\Support;

use Carbon\CarbonImmutable;
use Illuminate\Support\Facades\DB;

trait TestsLineQuotaClock
{
    private function freezeWithinQuotaMonth(): void
    {
        $instant = '2026-11-16T12:00:00+09:00';
        $this->travelTo(CarbonImmutable::parse($instant));
        $this->clockAt($instant);
    }

    private function clockAt(string $instant): void
    {
        // Only this test's throwaway schema shadows the database clock.
        $value = CarbonImmutable::parse($instant)->toIso8601String();
        DB::unprepared("CREATE OR REPLACE FUNCTION {$this->schema}.clock_timestamp() RETURNS timestamptz AS 'SELECT ''{$value}''::timestamptz' LANGUAGE sql;");
        DB::statement('SET search_path TO '.$this->schema.', pg_catalog');
    }
}
