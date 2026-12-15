<?php

namespace Tests\Integration;

use Database\Seeders\CatalogSeeder;
use Illuminate\Support\Facades\DB;
use Tests\TestCase;

/** Runs outside a test transaction: it rebuilds the database the way `<svc>-migrate` does. */
class CatalogSeedTest extends TestCase
{
    protected function setUp(): void
    {
        parent::setUp();
        $this->artisan('migrate:fresh')->assertSuccessful();
    }

    /** Production only runs `php artisan migrate`, so that alone must load the catalogue. */
    public function test_bib_011_the_migrations_load_the_catalogue(): void
    {
        $this->assertSame(32, DB::table('libro')->count());
        $this->assertSame(60, (int) DB::table('libro')->sum('ejemplares'));
    }

    /** [BIB-011] */
    public function test_bib_011_seeding_an_empty_database_twice_changes_nothing(): void
    {
        DB::table('libro')->delete();

        $this->seed(CatalogSeeder::class);
        $first = $this->rows();
        $this->seed(CatalogSeeder::class);

        $this->assertSame($first, $this->rows());
        $this->assertCount(32, $first);
        $this->assertSame(60, array_sum(array_column($first, 'ejemplares')));

        $expected = json_decode(
            (string) file_get_contents(database_path('seeders/data/libros.json')),
            true,
            flags: JSON_THROW_ON_ERROR,
        );
        $this->assertSame($expected, array_map(
            fn (array $row): array => array_diff_key($row, ['xmin' => null]),
            $first,
        ));
    }

    /** `xmin` changes whenever a row is rewritten, even with the same values. */
    private function rows(): array
    {
        return DB::table('libro')
            ->selectRaw('codigo, titulo, autor, anio, categoria, ejemplares, xmin::text as xmin')
            ->orderBy('codigo')
            ->get()
            ->map(fn (object $row): array => (array) $row)
            ->all();
    }
}
