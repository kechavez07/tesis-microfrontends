<?php

namespace App\GraphQL;

use RuntimeException;

/** An expected business failure, identified by its catalogue code. */
final class DomainError extends RuntimeException
{
    private function __construct(public readonly string $errorCode)
    {
        parent::__construct($errorCode);
    }

    public static function badInput(): self
    {
        return new self('BAD_USER_INPUT');
    }

    public static function noCopiesLeft(): self
    {
        return new self('SIN_EJEMPLARES');
    }

    public static function reservationLimit(): self
    {
        return new self('LIMITE_RESERVAS');
    }
}
