<?php

namespace App\GraphQL\Queries;

use App\GraphQL\Arguments;
use App\Models\Libro;

final class Libros
{
    /** @param array<string, mixed> $args */
    public function __invoke(mixed $root, array $args): array
    {
        $search = Arguments::search($args['busqueda'] ?? null);
        $limit = Arguments::limit($args['limite']);
        $offset = Arguments::offset($args['desplazamiento']);

        $query = Libro::query();

        if ($search !== null) {
            // Wildcards typed by the user are text, not patterns.
            $pattern = '%'.addcslashes($search, '\\%_').'%';
            $query->where(fn ($where) => $where->whereLike('titulo', $pattern)->orWhereLike('autor', $pattern));
        }

        return [
            'total' => (clone $query)->count(),
            'elementos' => $query->withActivas()
                // ICU: «Álgebra» belongs with the A, whatever the database locale is.
                ->orderByRaw('titulo collate "und-x-icu", codigo')
                ->skip($offset)
                ->take($limit)
                ->get(),
        ];
    }
}
