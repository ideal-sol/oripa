<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\Schema;

return new class extends Migration
{
    public function up(): void
    {
        Schema::table('draw_results', function (Blueprint $table): void {
            $table->string('grade_label', 16)->nullable();
        });
    }

    public function down(): void
    {
        throw new LogicException('Retain recorded draw grades and use a forward correction.');
    }
};
