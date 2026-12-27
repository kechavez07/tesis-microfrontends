<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Concerns\HasUuids;
use Illuminate\Database\Eloquent\Model;
use Illuminate\Database\Eloquent\Relations\BelongsTo;

class Reserva extends Model
{
    use HasUuids;

    public const ACTIVA = 'ACTIVA';

    public const CANCELADA = 'CANCELADA';

    public $timestamps = false;

    protected $table = 'reserva';

    protected $guarded = [];

    protected $casts = [
        'creada_en' => 'immutable_datetime',
        'cancelada_en' => 'immutable_datetime',
    ];

    public function libro(): BelongsTo
    {
        return $this->belongsTo(Libro::class, 'libro_codigo')->withCount('reservasActivas');
    }
}
