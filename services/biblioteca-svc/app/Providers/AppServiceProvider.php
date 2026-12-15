<?php

namespace App\Providers;

use Illuminate\Http\Request;
use Illuminate\Support\Facades\Auth;
use Illuminate\Support\ServiceProvider;

final class AppServiceProvider extends ServiceProvider
{
    public function boot(): void
    {
        // The only guard: it reads what the token middleware verified. No sessions.
        Auth::viaRequest('internal-token', fn (Request $request) => $request->attributes->get('identity'));
    }
}
