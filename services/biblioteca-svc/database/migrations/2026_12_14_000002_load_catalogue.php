<?php

use Database\Seeders\CatalogSeeder;
use Illuminate\Database\Migrations\Migration;

// Deployments only run `migrate`, so the fixed catalogue is loaded here.
return new class extends Migration
{
    public function up(): void
    {
        (new CatalogSeeder)->run();
    }
};
