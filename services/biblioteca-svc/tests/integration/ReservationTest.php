<?php

namespace Tests\Integration;

use Database\Seeders\CatalogSeeder;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Str;
use PHPUnit\Framework\Attributes\DataProvider;
use Tests\Support\CallsBiblioteca;
use Tests\TestCase;

class ReservationTest extends TestCase
{
    use CallsBiblioteca;
    use RefreshDatabase;

    private const RFC3339 = '/\A\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:\d{2})\z/';

    protected function setUp(): void
    {
        parent::setUp();
        $this->setUpBiblioteca();
        $this->seed(CatalogSeeder::class);
    }

    protected function tearDown(): void
    {
        $this->tearDownBiblioteca();
        parent::tearDown();
    }

    private function reserved(string $codigo, string $sub = self::ANA): string
    {
        $id = $this->reservar($codigo, $sub)->json('data.reservar.id');
        $this->assertNotNull($id);
        // Each reservation gets its own instant, so «newest first» is well defined.
        $this->travel(1)->seconds();

        return $id;
    }

    /** @return list<string> */
    private function misReservas(string $sub = self::ANA, ?string $estado = null): array
    {
        $response = $this->ask(
            'query ($e: EstadoReserva) { misReservas(estado: $e) { id } }',
            $estado === null ? [] : ['e' => $estado],
            $sub,
        );

        return array_column($response->json('data.misReservas'), 'id');
    }

    /** [BIB-003] */
    public function test_bib_003_reserving_an_available_book_takes_one_copy(): void
    {
        $response = $this->reservar('BIB-0001', self::DOCENTE, ['DOCENTE']);

        $reserva = $response->json('data.reservar');
        $this->assertSame('ACTIVA', $reserva['estado'], $response->getContent());
        $this->assertNull($reserva['canceladaEn']);
        $this->assertMatchesRegularExpression(self::RFC3339, $reserva['creadaEn']);
        $this->assertSame(['codigo' => 'BIB-0001', 'disponibles' => 2], $reserva['libro']);
        $this->assertSame(2, $this->disponibles('soledad'));
        $this->assertSame(self::DOCENTE, DB::table('reserva')->where('id', $reserva['id'])->value('usuario_ref'));
    }

    /** [BIB-004] */
    public function test_bib_004_a_book_without_copies_cannot_be_reserved(): void
    {
        $this->reserved('BIB-0005', self::BEA);

        $this->assertGraphQLError($this->reservar('BIB-0005'), 'SIN_EJEMPLARES');

        $this->assertSame(1, DB::table('reserva')->count());
        $this->assertSame(0, $this->disponibles('Ficciones'));
    }

    public function test_bib_004_an_unknown_book_is_a_bad_input(): void
    {
        $this->assertGraphQLError($this->reservar('BIB-9999'), 'BAD_USER_INPUT');
        $this->assertSame(0, DB::table('reserva')->count());
    }

    /** [BIB-005] */
    public function test_bib_005_no_more_than_three_active_reservations(): void
    {
        $first = $this->reserved('BIB-0001');
        $this->reserved('BIB-0002');
        $this->reserved('BIB-0003');

        $this->assertGraphQLError($this->reservar('BIB-0004'), 'LIMITE_RESERVAS');
        $this->assertSame(3, DB::table('reserva')->count());

        // Another user is not affected by this one's limit.
        $this->reserved('BIB-0004', self::BEA);

        $this->cancelar($first)->assertOk();
        $this->assertSame('ACTIVA', $this->reservar('BIB-0004')->json('data.reservar.estado'));
    }

    /** [BIB-006] */
    public function test_bib_006_each_user_sees_only_their_reservations_newest_first(): void
    {
        $older = $this->reserved('BIB-0001');
        $foreign = $this->reserved('BIB-0001', self::DOCENTE);
        $newer = $this->reserved('BIB-0002');
        $this->cancelar($older)->assertOk();

        $this->assertSame([$newer, $older], $this->misReservas());
        $this->assertSame([$foreign], $this->misReservas(self::DOCENTE));
        $this->assertSame([$newer], $this->misReservas(estado: 'ACTIVA'));
        $this->assertSame([$older], $this->misReservas(estado: 'CANCELADA'));
        $this->assertSame(
            [$newer],
            array_column($this->ask('{ misReservas(limite: 1) { id } }')->json('data.misReservas'), 'id'),
        );
    }

    public function test_bib_006_the_limit_of_mis_reservas_is_bounded(): void
    {
        foreach ([0, 51] as $limite) {
            $this->assertGraphQLError(
                $this->ask('query ($l: Int) { misReservas(limite: $l) { id } }', ['l' => $limite]),
                'BAD_USER_INPUT',
            );
        }
    }

    /** [BIB-007] */
    public function test_bib_007_cancelling_an_own_reservation_frees_the_copy_and_is_idempotent(): void
    {
        $id = $this->reserved('BIB-0001');

        $cancelled = $this->cancelar($id)->json('data.cancelarReserva');

        $this->assertSame('CANCELADA', $cancelled['estado']);
        $this->assertMatchesRegularExpression(self::RFC3339, $cancelled['canceladaEn']);
        $this->assertSame(3, $cancelled['libro']['disponibles']);

        $this->travel(1)->minutes();
        $this->assertSame($cancelled, $this->cancelar($id)->json('data.cancelarReserva'));
    }

    /** @return iterable<string, array{string}> */
    public static function missingIds(): iterable
    {
        yield 'a UUID that does not exist' => ['6b1f2c0e-0000-4000-8000-00000000dead'];
        yield 'an id that is not a UUID' => ['1 OR 1=1'];
    }

    /** [BIB-008] [TOK-009] */
    #[DataProvider('missingIds')]
    public function test_bib_008_a_foreign_reservation_looks_exactly_like_a_missing_one(string $missing): void
    {
        $id = $this->reserved('BIB-0001');

        $foreign = $this->cancelar($id, self::BEA);
        $unknown = $this->cancelar($missing, self::BEA);

        $this->assertGraphQLError($foreign, 'FORBIDDEN');
        $this->assertSame($foreign->getContent(), $unknown->getContent());
        $this->assertSame('ACTIVA', DB::table('reserva')->where('id', $id)->value('estado'));
        $this->assertSame(2, $this->disponibles('soledad'));
    }

    /** [TOK-009] */
    public function test_tok_009_a_denied_access_is_audited(): void
    {
        $id = $this->reserved('BIB-0001');
        $this->captureLogs();

        $this->cancelar($id, self::BEA);

        $events = array_values(array_filter(
            $this->logLines(),
            fn (array $line): bool => $line['message'] === 'access denied',
        ));
        $this->assertCount(1, $events);
        $this->assertNotEmpty($events[0]['correlation_id']);
        $this->assertStringNotContainsString('Bearer', $this->rawLogs());
    }

    /** @return iterable<string, array{list<string>}> */
    public static function rolesWithoutAccess(): iterable
    {
        yield 'administrator' => [['ADMIN']];
        yield 'no role' => [[]];
    }

    /** [BIB-010] */
    #[DataProvider('rolesWithoutAccess')]
    public function test_bib_010_only_students_and_teachers_operate(array $roles): void
    {
        $id = $this->reserved('BIB-0001');

        foreach ([
            $this->ask('{ libros { total } }', [], self::ANA, $roles),
            $this->ask('{ misReservas { id } }', [], self::ANA, $roles),
            $this->reservar('BIB-0002', self::ANA, $roles),
            // Even over a reservation with the caller's own `sub`.
            $this->cancelar($id, self::ANA, $roles),
            $this->cancelar((string) Str::uuid(), self::ANA, $roles),
        ] as $response) {
            $this->assertGraphQLError($response, 'FORBIDDEN');
        }

        $this->assertSame(1, DB::table('reserva')->where('estado', 'ACTIVA')->count());
        $this->assertSame(1, DB::table('reserva')->count());
    }
}
