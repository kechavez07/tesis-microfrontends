<?php

namespace Tests\Integration;

use Illuminate\Foundation\Testing\RefreshDatabase;
use PHPUnit\Framework\Attributes\DataProvider;
use RuntimeException;
use Tests\Support\CallsBiblioteca;
use Tests\TestCase;

/** R14 and R11: errors follow contracts/graphql/errores.json and the detail stays in the log. */
class GraphQLErrorTest extends TestCase
{
    use CallsBiblioteca;
    use RefreshDatabase;

    private const REQUEST_ID = '7f1c0a52-0000-4000-8000-000000000001';

    protected function setUp(): void
    {
        parent::setUp();
        $this->setUpBiblioteca();
    }

    protected function tearDown(): void
    {
        $this->tearDownBiblioteca();
        parent::tearDown();
    }

    /** [BIB-012] */
    public function test_an_unhandled_exception_is_answered_and_logged_without_its_detail(): void
    {
        $this->app->bind(
            'App\Library\ReservationRepository',
            fn () => throw new RuntimeException('SECRETO-PRUEBA'),
        );
        $this->captureLogs();

        $response = $this->ask('{ misReservas { id } }', headers: ['X-Request-Id' => self::REQUEST_ID]);

        $this->assertGraphQLError($response, 'INTERNAL_SERVER_ERROR');
        foreach (['SECRETO-PRUEBA', 'RuntimeException', 'stacktrace', 'exception', 'debugMessage', 'locations'] as $leak) {
            $this->assertStringNotContainsString($leak, $response->getContent());
        }

        $events = array_values(array_filter($this->logLines(), fn (array $line): bool => $line['level'] === 'error'));
        $this->assertCount(1, $events);
        $this->assertSame(self::REQUEST_ID, $events[0]['correlation_id']);
        $this->assertSame(RuntimeException::class, $events[0]['exception']);
        $this->assertNotEmpty($events[0]['trace']);
        $this->assertStringNotContainsString('SECRETO-PRUEBA', $this->rawLogs());
        $this->assertStringNotContainsString('Bearer', $this->rawLogs());
    }

    /** @return iterable<string, array{string}> */
    public static function invalidOperations(): iterable
    {
        yield 'syntax error' => ['{ libros {'];
        yield 'unknown field' => ['{ libros { total secreto } }'];
        yield 'missing argument' => ['mutation { reservar { id } }'];
        yield 'wrong argument type' => ['{ libros(limite: "diez") { total } }'];
        yield 'introspection' => ['{ __schema { types { name } } }'];
    }

    #[DataProvider('invalidOperations')]
    public function test_an_invalid_operation_is_a_bad_input_without_detail(string $query): void
    {
        $this->assertGraphQLError($this->ask($query), 'BAD_USER_INPUT');
    }
}
