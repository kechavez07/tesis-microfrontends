<?php

namespace App\GraphQL\Mutations;

use App\Library\ReservationRepository;
use App\Models\Reserva;
use Nuwave\Lighthouse\Support\Contracts\GraphQLContext;

final class Reservar
{
    public function __construct(private readonly ReservationRepository $reservations) {}

    /** @param array{codigoLibro: string} $args */
    public function __invoke(mixed $root, array $args, GraphQLContext $context): Reserva
    {
        return $this->reservations->reserve($context->user()->getAuthIdentifier(), $args['codigoLibro']);
    }
}
