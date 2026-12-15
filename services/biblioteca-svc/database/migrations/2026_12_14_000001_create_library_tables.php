<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\Schema;

// Forward only (R13).
return new class extends Migration
{
    public function up(): void
    {
        Schema::create('libro', function (Blueprint $table): void {
            $table->string('codigo')->primary();
            $table->string('titulo');
            $table->string('autor');
            $table->smallInteger('anio');
            $table->string('categoria');
            $table->smallInteger('ejemplares');
        });

        Schema::create('reserva', function (Blueprint $table): void {
            $table->uuid('id')->primary();
            // Logical reference to auth-svc's usuario.id (R10).
            $table->uuid('usuario_ref');
            $table->string('libro_codigo');
            $table->enum('estado', ['ACTIVA', 'CANCELADA']);
            $table->timestampTz('creada_en');
            $table->timestampTz('cancelada_en')->nullable();

            $table->foreign('libro_codigo')->references('codigo')->on('libro');
            $table->index(['usuario_ref', 'estado']);
            $table->index(['libro_codigo', 'estado']);
        });
    }
};
