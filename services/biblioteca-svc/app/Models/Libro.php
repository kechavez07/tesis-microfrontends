<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Builder;
use Illuminate\Database\Eloquent\Casts\Attribute;
use Illuminate\Database\Eloquent\Model;
use Illuminate\Database\Eloquent\Relations\HasMany;

class Libro extends Model
{
    public $incrementing = false;

    public $timestamps = false;

    protected $table = 'libro';

    protected $primaryKey = 'codigo';

    protected $keyType = 'string';

    public function reservasActivas(): HasMany
    {
        return $this->hasMany(Reserva::class, 'libro_codigo')->where('estado', Reserva::ACTIVA);
    }

    /** Loads the count that `disponibles` needs in the same query. */
    public function scopeWithActivas(Builder $query): void
    {
        $query->withCount('reservasActivas');
    }

    protected function disponibles(): Attribute
    {
        return Attribute::get(fn (): int => max(
            0,
            $this->ejemplares - ($this->reservas_activas_count ?? $this->reservasActivas()->count()),
        ));
    }
}
