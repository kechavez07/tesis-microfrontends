<?php

namespace App\GraphQL;

/** The `biblioteca` entries of contracts/graphql/errores.json; a contract test keeps them equal. */
final class ErrorCatalog
{
    public const MESSAGES = [
        'BAD_USER_INPUT' => 'Solicitud no válida',
        'FORBIDDEN' => 'Operación no permitida',
        'INTERNAL_SERVER_ERROR' => 'Error interno',
        'SIN_EJEMPLARES' => 'No hay ejemplares disponibles',
        'LIMITE_RESERVAS' => 'Se alcanzó el límite de reservas',
    ];
}
