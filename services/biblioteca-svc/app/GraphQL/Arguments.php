<?php

namespace App\GraphQL;

/** Ranges the SDL cannot express; anything outside them is BAD_USER_INPUT. */
final class Arguments
{
    /** `limite` between 1 and 50, as the contract says for every list. */
    public static function limit(?int $limit): int
    {
        return $limit !== null && $limit >= 1 && $limit <= 50 ? $limit : throw DomainError::badInput();
    }

    public static function offset(?int $offset): int
    {
        return $offset !== null && $offset >= 0 ? $offset : throw DomainError::badInput();
    }

    /** Between 1 and 100 characters once trimmed, or absent. */
    public static function search(?string $search): ?string
    {
        if ($search === null) {
            return null;
        }

        $length = mb_strlen($search = trim($search));

        return $length >= 1 && $length <= 100 ? $search : throw DomainError::badInput();
    }
}
