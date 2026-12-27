<?php

namespace Tests\Integration;

use Database\Seeders\CatalogSeeder;
use Illuminate\Foundation\Testing\RefreshDatabase;
use PHPUnit\Framework\Attributes\DataProvider;
use Tests\Support\CallsBiblioteca;
use Tests\TestCase;

class CatalogSearchTest extends TestCase
{
    use CallsBiblioteca;
    use RefreshDatabase;

    private const SEARCH = 'query ($b: String, $l: Int, $d: Int) {
        libros(busqueda: $b, limite: $l, desplazamiento: $d) {
            total
            elementos { codigo titulo autor anio categoria ejemplares disponibles }
        }
    }';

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

    /** @return iterable<string, array{string}> */
    public static function searches(): iterable
    {
        yield 'title in capitals' => ['SOLEDAD'];
        yield 'author in lower case' => ['garcía márquez'];
        yield 'accented capitals' => ['GARCÍA'];
        yield 'surrounding spaces' => ['  soledad  '];
    }

    /** [BIB-001] */
    #[DataProvider('searches')]
    public function test_bib_001_it_searches_by_title_or_author_ignoring_case(string $busqueda): void
    {
        $response = $this->ask(self::SEARCH, ['b' => $busqueda]);

        $this->assertSame(1, $response->json('data.libros.total'), $response->getContent());
        $this->assertSame([[
            'codigo' => 'BIB-0001',
            'titulo' => 'Cien años de soledad',
            'autor' => 'Gabriel García Márquez',
            'anio' => 1967,
            'categoria' => 'Literatura',
            'ejemplares' => 3,
            'disponibles' => 3,
        ]], $response->json('data.libros.elementos'));
    }

    /** Wildcards are text to look for, not patterns. */
    public function test_bib_001_like_wildcards_are_taken_literally(): void
    {
        foreach (['%', '_', '\\'] as $busqueda) {
            $this->assertSame(0, $this->ask(self::SEARCH, ['b' => $busqueda])->json('data.libros.total'), $busqueda);
        }
    }

    /** @return iterable<string, array{array<string, mixed>}> */
    public static function outOfRange(): iterable
    {
        yield 'search of 101 characters' => [['b' => str_repeat('a', 101)]];
        yield 'search of only spaces' => [['b' => '   ']];
        yield 'empty search' => [['b' => '']];
        yield 'limit 0' => [['l' => 0]];
        yield 'limit 51' => [['l' => 51]];
        yield 'explicit null limit' => [['l' => null]];
        yield 'negative offset' => [['d' => -1]];
    }

    /** [BIB-002] */
    #[DataProvider('outOfRange')]
    public function test_bib_002_parameters_out_of_range_are_rejected(array $variables): void
    {
        $this->assertGraphQLError(
            $this->ask(self::SEARCH, $variables, self::DOCENTE, ['DOCENTE']),
            'BAD_USER_INPUT',
        );
    }

    /** [BIB-002] */
    public function test_bib_002_the_limits_themselves_are_accepted(): void
    {
        $this->assertSame(32, count($this->ask(self::SEARCH, ['l' => 50])->json('data.libros.elementos')));
        $this->assertSame(1, count($this->ask(self::SEARCH, ['l' => 1])->json('data.libros.elementos')));
        $this->assertSame(0, $this->ask(self::SEARCH, ['b' => str_repeat('a', 100)])->json('data.libros.total'));
    }

    /** [BIB-002] */
    public function test_bib_002_without_arguments_it_pages_the_catalogue_by_title(): void
    {
        $first = $this->ask('{ libros { total elementos { titulo } } }', [], self::DOCENTE, ['DOCENTE']);
        $second = $this->ask(self::SEARCH, ['d' => 20]);

        $this->assertSame(32, $first->json('data.libros.total'));
        $this->assertCount(20, $first->json('data.libros.elementos'));
        $this->assertCount(12, $second->json('data.libros.elementos'));
        // Alphabetical order: accented initials sit with their letter, not after «z».
        $this->assertSame([
            'Álgebra lineal y sus aplicaciones',
            'Applied Cryptography',
            'Artificial Intelligence: A Modern Approach',
            'Building Microservices',
            'Cálculo de una variable',
            'Cien años de soledad',
            'Clean Code',
        ], array_slice(array_column($first->json('data.libros.elementos'), 'titulo'), 0, 7));
        $this->assertEmpty(array_intersect(
            array_column($first->json('data.libros.elementos'), 'titulo'),
            array_column($second->json('data.libros.elementos'), 'titulo'),
        ));
    }
}
