<?php

namespace Tests\Integration;

use Database\Seeders\CatalogSeeder;
use Illuminate\Support\Facades\DB;
use Tests\Support\CallsBiblioteca;
use Tests\TestCase;

/**
 * Real concurrency: two processes, two connections and committed data. The test holds the book
 * rows until both requests are waiting on a lock, so they always overlap.
 */
class ConcurrentReservationTest extends TestCase
{
    use CallsBiblioteca;

    protected function setUp(): void
    {
        parent::setUp();
        $this->setUpBiblioteca();
        $this->artisan('migrate:fresh')->assertSuccessful();
        $this->seed(CatalogSeeder::class);
    }

    protected function tearDown(): void
    {
        DB::table('reserva')->delete();
        $this->tearDownBiblioteca();
        parent::tearDown();
    }

    /** [BIB-009] */
    public function test_bib_009_two_users_cannot_both_take_the_last_copy(): void
    {
        $responses = $this->race(['BIB-0005'], [[self::ANA, 'BIB-0005'], [self::BEA, 'BIB-0005']]);

        $this->assertSame(['ACTIVA', 'SIN_EJEMPLARES'], $this->outcomes($responses));
        $this->assertSame(1, DB::table('reserva')->where('estado', 'ACTIVA')->count());
    }

    /** [BIB-005] The limit holds too when the two requests are for different books. */
    public function test_bib_005_one_user_cannot_pass_the_limit_with_simultaneous_requests(): void
    {
        foreach (['BIB-0001', 'BIB-0002'] as $codigo) {
            $this->reservar($codigo)->assertOk();
        }

        $responses = $this->race(['BIB-0003', 'BIB-0004'], [[self::ANA, 'BIB-0003'], [self::ANA, 'BIB-0004']]);

        $this->assertSame(['ACTIVA', 'LIMITE_RESERVAS'], $this->outcomes($responses));
        $this->assertSame(3, DB::table('reserva')->where('estado', 'ACTIVA')->count());
    }

    /**
     * @param  list<string>  $locked
     * @param  list<array{string, string}>  $requests  user and book code
     * @return list<array<string, mixed>>
     */
    private function race(array $locked, array $requests): array
    {
        DB::beginTransaction();
        DB::table('libro')->whereIn('codigo', $locked)->lockForUpdate()->get();

        $running = array_map(fn (array $request): array => $this->start(...$request), $requests);

        $blocked = $this->waitForBlockedSessions(count($requests));
        DB::commit();

        $outputs = array_map(function (array $process): array {
            [$handle, $pipes] = $process;
            $output = [stream_get_contents($pipes[1]), stream_get_contents($pipes[2])];
            proc_close($handle);

            return $output;
        }, $running);

        $this->assertSame(count($requests), $blocked, 'the requests did not overlap: '.json_encode($outputs));

        return array_map(
            fn (array $output): array => json_decode($output[0], true) ?? $this->fail(implode($output)),
            $outputs,
        );
    }

    /** @return array{resource, array<int, resource>} */
    private function start(string $sub, string $codigo): array
    {
        $body = json_encode([
            'query' => 'mutation ($c: String!) { reservar(codigoLibro: $c) { estado } }',
            'variables' => ['c' => $codigo],
        ]);

        $handle = proc_open(
            [PHP_BINARY, base_path('tests/Support/concurrent_request.php'), $this->cachePath, $this->token($sub), $body],
            [1 => ['pipe', 'w'], 2 => ['pipe', 'w']],
            $pipes,
        );

        return [$handle, $pipes];
    }

    /** How many sessions ended up waiting on a lock, giving them up to 15 seconds. */
    private function waitForBlockedSessions(int $expected): int
    {
        $deadline = microtime(true) + 15;

        do {
            // pg_locks is live, unlike the statistics views inside a transaction.
            $blocked = DB::selectOne('select count(distinct pid) as n from pg_locks where not granted')->n;

            if ($blocked >= $expected) {
                break;
            }

            usleep(50_000);
        } while (microtime(true) < $deadline);

        return (int) $blocked;
    }

    /**
     * @param  list<array<string, mixed>>  $responses
     * @return list<string>
     */
    private function outcomes(array $responses): array
    {
        $outcomes = array_map(
            fn (array $response): string => $response['data']['reservar']['estado']
                ?? $response['errors'][0]['extensions']['code']
                ?? json_encode($response),
            $responses,
        );
        sort($outcomes);

        return $outcomes;
    }
}
