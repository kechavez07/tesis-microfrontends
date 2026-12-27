<?php

namespace App\GraphQL\Queries;

use App\GraphQL\Arguments;
use App\Library\ReservationRepository;
use Illuminate\Database\Eloquent\Collection;
use Nuwave\Lighthouse\Support\Contracts\GraphQLContext;

final class MisReservas
{
    /** @param array<string, mixed> $args */
    public function __invoke(mixed $root, array $args, GraphQLContext $context): Collection
    {
        $limit = Arguments::limit($args['limite']);

        // Resolved here, so a failing dependency is a field error and not a broken request.
        return app(ReservationRepository::class)->forUser(
            $context->user()->getAuthIdentifier(),
            $args['estado'] ?? null,
            $limit,
        );
    }
}
