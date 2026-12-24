<?php

namespace Tests\Unit;

use PHPUnit\Framework\Attributes\DataProvider;
use Tests\Support\CallsBiblioteca;
use Tests\TestCase;

/**
 * R6 and R15: no interactive documentation and no GraphQL path other than /graphql, the one
 * the bff calls. /graphql/biblioteca is only the bff's public route.
 */
class SurfaceTest extends TestCase
{
    use CallsBiblioteca;

    /** @return iterable<string, array{string}> */
    public static function closedPaths(): iterable
    {
        foreach (['/graphql/biblioteca', '/graphiql', '/graphql-playground', '/up', '/storage/x'] as $path) {
            yield $path => [$path];
        }
    }

    /** [TOK-016] */
    public function test_tok_016_graphql_is_served_at_the_path_the_bff_calls(): void
    {
        $this->setUpBiblioteca();
        $query = ['query' => '{ __typename }'];

        $this->postJson('/graphql', $query)->assertUnauthorized();
        $this->postJson('/graphql', $query, ['Authorization' => 'Bearer '.$this->token('bff', [])])
            ->assertUnauthorized();
        $this->postJson('/graphql', $query, ['Authorization' => 'Bearer '.$this->token(self::ANA)])
            ->assertOk()
            ->assertJsonPath('data.__typename', 'Query');

        $this->tearDownBiblioteca();
    }

    #[DataProvider('closedPaths')]
    public function test_r15_the_path_is_not_exposed(string $path): void
    {
        $this->get($path)->assertNotFound();
        $this->postJson($path, ['query' => '{ __schema { types { name } } }'])->assertNotFound();
    }

    public function test_r15_introspection_is_disabled(): void
    {
        $this->assertSame(1, config('lighthouse.security.disable_introspection'));
    }
}
