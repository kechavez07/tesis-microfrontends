<?php

namespace App\Http\Middleware;

use App\Auth\InternalTokenVerifier;
use App\Auth\InvalidToken;
use Closure;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\Auth;
use Illuminate\Support\Facades\Log;
use Symfony\Component\HttpFoundation\Response;

/** R4: no request reaches GraphQL without a valid internal token. Identity headers are never read. */
final class AuthenticateInternalToken
{
    public function __construct(private readonly InternalTokenVerifier $verifier) {}

    public function handle(Request $request, Closure $next): Response
    {
        try {
            $identity = $this->verifier->verify($request->bearerToken());
        } catch (InvalidToken $invalid) {
            Log::warning('token rejected', ['reason' => $invalid->getMessage()]);
            abort(401);
        }

        $request->attributes->set('identity', $identity);
        // Set on every request: a guard must never keep the caller of an earlier one.
        Auth::guard('internal')->setUser($identity);

        return $next($request);
    }
}
