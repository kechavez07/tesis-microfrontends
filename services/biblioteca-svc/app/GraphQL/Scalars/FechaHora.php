<?php

namespace App\GraphQL\Scalars;

use DateTimeInterface;
use GraphQL\Error\InvariantViolation;
use GraphQL\Type\Definition\ScalarType;

/** RFC 3339 date and time, output only: the contract takes no dates as input. */
final class FechaHora extends ScalarType
{
    public function serialize(mixed $value): string
    {
        return $value instanceof DateTimeInterface
            ? $value->format(DateTimeInterface::RFC3339)
            : throw new InvariantViolation('FechaHora expects a date');
    }

    public function parseValue(mixed $value): never
    {
        throw new InvariantViolation('FechaHora is not an input type');
    }

    public function parseLiteral($valueNode, ?array $variables = null): never
    {
        throw new InvariantViolation('FechaHora is not an input type');
    }
}
