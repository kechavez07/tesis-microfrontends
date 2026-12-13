<?php

namespace Tests\Integration;

use Illuminate\Support\Facades\DB;
use Tests\TestCase;

/** Scaffold §3.2: health against the real database. */
class HealthTest extends TestCase
{
    public function test_health_returns_ok_when_the_database_answers(): void
    {
        $response = $this->get('/health');

        $response->assertOk();
        $this->assertSame('{"status":"ok"}', $response->getContent());
    }

    public function test_r14_health_returns_503_without_details_when_the_database_is_down(): void
    {
        config(['database.connections.pgsql.port' => 1]);
        DB::purge('pgsql');

        $response = $this->get('/health');

        $response->assertStatus(503);
        $this->assertSame('{"status":"error"}', $response->getContent());
    }
}
