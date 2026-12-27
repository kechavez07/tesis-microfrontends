<?php

namespace App\Http\Middleware;

use Closure;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\Context;
use Illuminate\Support\Facades\Log;
use Illuminate\Support\Str;
use Symfony\Component\HttpFoundation\Response;

/** One JSON line per request (R11). Never headers, query strings or bodies. */
final class LogRequest
{
    private const SAFE_REQUEST_ID = '/\A[A-Za-z0-9._-]{1,128}\z/';

    public function handle(Request $request, Closure $next): Response
    {
        $incoming = (string) $request->header('X-Request-Id');

        Context::add(
            'correlation_id',
            preg_match(self::SAFE_REQUEST_ID, $incoming) === 1 ? $incoming : (string) Str::uuid(),
        );

        $response = $next($request);

        Log::info('request', [
            'method' => $request->method(),
            'path' => '/'.ltrim($request->path(), '/'),
            'status' => $response->getStatusCode(),
        ]);

        return $response;
    }
}
