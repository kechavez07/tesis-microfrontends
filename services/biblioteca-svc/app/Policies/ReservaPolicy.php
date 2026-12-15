<?php

namespace App\Policies;

use App\Auth\Identity;
use App\Models\Reserva;

/** By role, and by ownership for a given reservation (R4). */
final class ReservaPolicy
{
    public function viewAny(Identity $user): bool
    {
        return $this->usesLibrary($user);
    }

    public function create(Identity $user): bool
    {
        return $this->usesLibrary($user);
    }

    public function cancelAny(Identity $user): bool
    {
        return $this->usesLibrary($user);
    }

    public function cancel(Identity $user, Reserva $reserva): bool
    {
        return $this->usesLibrary($user) && $reserva->usuario_ref === $user->getAuthIdentifier();
    }

    private function usesLibrary(Identity $user): bool
    {
        return $user->hasAnyRole('ESTUDIANTE', 'DOCENTE');
    }
}
