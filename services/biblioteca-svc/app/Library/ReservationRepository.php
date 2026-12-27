<?php

namespace App\Library;

use App\Auth\Identity;
use App\GraphQL\DomainError;
use App\Models\Libro;
use App\Models\Reserva;
use Illuminate\Auth\Access\AuthorizationException;
use Illuminate\Database\Eloquent\Collection;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Gate;
use Illuminate\Support\Str;

final class ReservationRepository
{
    private const MAX_ACTIVE = 3;

    /** @return Collection<int, Reserva> newest first */
    public function forUser(string $userId, ?string $estado, int $limit): Collection
    {
        return Reserva::query()
            ->with('libro')
            ->where('usuario_ref', $userId)
            ->when($estado !== null, fn ($query) => $query->where('estado', $estado))
            // UUIDv7 ids grow with time: they settle reservations of the same second.
            ->orderByDesc('creada_en')
            ->orderByDesc('id')
            ->limit($limit)
            ->get();
    }

    /**
     * Checks and writes in one transaction. The user lock protects the limit across different
     * books; the book row lock protects the last copy. Always taken in this order.
     */
    public function reserve(string $userId, string $bookCode): Reserva
    {
        return DB::transaction(function () use ($userId, $bookCode): Reserva {
            DB::select('select pg_advisory_xact_lock(hashtextextended(?, 0))', [$userId]);

            $book = Libro::query()->lockForUpdate()->find($bookCode) ?? throw DomainError::badInput();

            if ($book->reservasActivas()->count() >= $book->ejemplares) {
                throw DomainError::noCopiesLeft();
            }

            $active = Reserva::query()->where('usuario_ref', $userId)->where('estado', Reserva::ACTIVA)->count();

            if ($active >= self::MAX_ACTIVE) {
                throw DomainError::reservationLimit();
            }

            return Reserva::create([
                'usuario_ref' => $userId,
                'libro_codigo' => $book->codigo,
                'estado' => Reserva::ACTIVA,
                'creada_en' => now(),
                'cancelada_en' => null,
            ]);
        });
    }

    /** A missing reservation and someone else's are denied in exactly the same way. */
    public function cancel(Identity $user, string $id): Reserva
    {
        return DB::transaction(function () use ($user, $id): Reserva {
            $reserva = Str::isUuid($id) ? Reserva::query()->lockForUpdate()->find($id) : null;

            if ($reserva === null || Gate::forUser($user)->denies('cancel', $reserva)) {
                throw new AuthorizationException;
            }

            if ($reserva->estado === Reserva::ACTIVA) {
                $reserva->update(['estado' => Reserva::CANCELADA, 'cancelada_en' => now()]);
            }

            return $reserva;
        });
    }
}
