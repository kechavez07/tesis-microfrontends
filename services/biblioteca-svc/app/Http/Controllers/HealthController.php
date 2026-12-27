<?php

namespace App\Http\Controllers;

use Illuminate\Http\JsonResponse;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Log;
use Throwable;

final class HealthController
{
    public function __invoke(): JsonResponse
    {
        try {
            DB::select('select 1');
        } catch (Throwable) {
            Log::warning('database unavailable');

            return new JsonResponse(['status' => 'error'], 503);
        }

        return new JsonResponse(['status' => 'ok']);
    }
}
