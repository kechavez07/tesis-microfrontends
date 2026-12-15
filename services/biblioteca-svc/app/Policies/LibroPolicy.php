<?php

namespace App\Policies;

use App\Auth\Identity;

/** Only students and teachers use the library (ADR-0022, BIB-010). */
final class LibroPolicy
{
    public function viewAny(Identity $user): bool
    {
        return $user->hasAnyRole('ESTUDIANTE', 'DOCENTE');
    }
}
