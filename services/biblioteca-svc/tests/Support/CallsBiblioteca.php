<?php

namespace Tests\Support;

use Illuminate\Support\Facades\File;
use Illuminate\Support\Facades\Http;
use Illuminate\Testing\TestResponse;

/** Calls POST /graphql/biblioteca with a real internal token; the bff keys are already cached. */
trait CallsBiblioteca
{
    private const ANA = '00000000-0000-4000-8000-000000000102';

    private const BEA = '00000000-0000-4000-8000-000000000103';

    private const DOCENTE = '00000000-0000-4000-8000-000000000101';

    private const MESSAGES = [
        'BAD_USER_INPUT' => 'Solicitud no válida',
        'FORBIDDEN' => 'Operación no permitida',
        'INTERNAL_SERVER_ERROR' => 'Error interno',
        'SIN_EJEMPLARES' => 'No hay ejemplares disponibles',
        'LIMITE_RESERVAS' => 'Se alcanzó el límite de reservas',
    ];

    private const RESERVA = 'id estado creadaEn canceladaEn libro { codigo disponibles }';

    protected InternalTokens $bff;

    protected string $cachePath;

    protected function setUpBiblioteca(): void
    {
        $this->bff = new InternalTokens;
        $this->cachePath = sys_get_temp_dir().'/jwks-'.bin2hex(random_bytes(8));
        File::ensureDirectoryExists($this->cachePath);
        File::put($this->cachePath.'/jwks.json', json_encode([$this->bff->jwk()]));
        config(['internal_token.cache_path' => $this->cachePath]);
        Http::preventStrayRequests();
    }

    protected function tearDownBiblioteca(): void
    {
        File::deleteDirectory($this->cachePath);
    }

    /** @param list<string> $roles */
    protected function token(string $sub, array $roles = ['ESTUDIANTE']): string
    {
        return $this->bff->sign(InternalTokens::claims(['sub' => $sub, 'roles' => $roles]));
    }

    /**
     * @param  array<string, mixed>  $variables
     * @param  list<string>  $roles
     * @param  array<string, string>  $headers
     */
    protected function ask(
        string $query,
        array $variables = [],
        string $sub = self::ANA,
        array $roles = ['ESTUDIANTE'],
        array $headers = [],
    ): TestResponse {
        return $this->postJson(
            '/graphql/biblioteca',
            ['query' => $query] + ($variables === [] ? [] : ['variables' => $variables]),
            $headers + ['Authorization' => 'Bearer '.$this->token($sub, $roles)],
        );
    }

    /** @param list<string> $roles */
    protected function reservar(string $codigo, string $sub = self::ANA, array $roles = ['ESTUDIANTE']): TestResponse
    {
        return $this->ask(
            'mutation ($c: String!) { reservar(codigoLibro: $c) { '.self::RESERVA.' } }',
            ['c' => $codigo],
            $sub,
            $roles,
        );
    }

    /** @param list<string> $roles */
    protected function cancelar(string $id, string $sub = self::ANA, array $roles = ['ESTUDIANTE']): TestResponse
    {
        return $this->ask(
            'mutation ($id: ID!) { cancelarReserva(id: $id) { '.self::RESERVA.' } }',
            ['id' => $id],
            $sub,
            $roles,
        );
    }

    protected function disponibles(string $titulo): int
    {
        return $this->ask('query ($b: String) { libros(busqueda: $b) { elementos { disponibles } } }', ['b' => $titulo])
            ->json('data.libros.elementos.0.disponibles');
    }

    /** One error, with the catalogue message and nothing besides message, path and code (R14). */
    protected function assertGraphQLError(TestResponse $response, string $code): void
    {
        $response->assertOk();
        $errors = $response->json('errors');

        $this->assertCount(1, $errors, $response->getContent());
        $this->assertSame(self::MESSAGES[$code], $errors[0]['message']);
        $this->assertSame(['code' => $code], $errors[0]['extensions']);
        $this->assertSame([], array_diff(array_keys($errors[0]), ['message', 'path', 'extensions']));
        $this->assertNull($response->json('data'));
    }
}
