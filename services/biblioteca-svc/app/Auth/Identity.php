<?php

namespace App\Auth;

use Illuminate\Auth\GenericUser;

/** The caller, taken only from a verified internal token. `id` is the logical user UUID (R10). */
final class Identity extends GenericUser
{
    /** @param list<string> $roles */
    public function __construct(string $sub, array $roles)
    {
        parent::__construct(['id' => $sub, 'roles' => $roles]);
    }

    public function hasAnyRole(string ...$roles): bool
    {
        return array_intersect($roles, $this->attributes['roles']) !== [];
    }
}
