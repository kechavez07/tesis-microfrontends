<?php

namespace Database\Seeders;

use Illuminate\Database\Seeder;
use Illuminate\Support\Facades\DB;

/** The fixed catalogue (BIB-011). Existing books are never touched, so it can run again. */
class CatalogSeeder extends Seeder
{
    public function run(): void
    {
        $books = json_decode(
            (string) file_get_contents(__DIR__.'/data/libros.json'),
            true,
            flags: JSON_THROW_ON_ERROR,
        );

        DB::table('libro')->insertOrIgnore($books);
    }
}
