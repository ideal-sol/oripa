<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Support\Facades\DB;

return new class extends Migration
{
    public function up(): void
    {
        DB::statement("ALTER TABLE stripe_checkout_attempts ADD COLUMN request_link_display text NULL CHECK (request_link_display IN ('never', 'auto'))");
    }

    public function down(): void
    {
        throw new LogicException('Retain the Stripe attempt request snapshot and use a forward correction.');
    }
};
