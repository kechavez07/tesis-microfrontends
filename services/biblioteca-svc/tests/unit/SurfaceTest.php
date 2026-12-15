<?php

namespace Tests\Unit;

use PHPUnit\Framework\Attributes\DataProvider;
use Tests\TestCase;

/** R6 and R15: no interactive documentation and no GraphQL path other than /graphql/biblioteca. */
class SurfaceTest extends TestCase
{
    /** @return iterable<string, array{string}> */
    public static function closedPaths(): iterable
    {
        foreach (['/graphql', '/graphiql', '/graphql-playground', '/up', '/storage/x'] as $path) {
            yield $path => [$path];
        }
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
