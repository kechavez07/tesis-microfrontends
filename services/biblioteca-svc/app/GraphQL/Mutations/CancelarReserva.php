<?php

namespace App\GraphQL\Mutations;

use App\Library\ReservationRepository;
use App\Models\Reserva;
use Nuwave\Lighthouse\Support\Contracts\GraphQLContext;

final class CancelarReserva
{
    public function __construct(private readonly ReservationRepository $reservations) {}

    /** @param array{id: string} $args */
    public function __invoke(mixed $root, array $args, GraphQLContext $context): Reserva
    {
        return $this->reservations->cancel($context->user(), $args['id']);
    }
}
