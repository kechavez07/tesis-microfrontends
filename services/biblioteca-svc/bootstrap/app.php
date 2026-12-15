<?php

use App\Http\Controllers\HealthController;
use App\Http\Middleware\LogRequest;
use App\Providers\AppServiceProvider;
use Illuminate\Foundation\Application;
use Illuminate\Foundation\Configuration\Exceptions;
use Illuminate\Foundation\Configuration\Middleware;
use Illuminate\Foundation\Http\Middleware\ConvertEmptyStringsToNull;
use Illuminate\Foundation\Http\Middleware\TrimStrings;
use Illuminate\Http\JsonResponse;
use Illuminate\Support\Facades\Log;
use Illuminate\Support\Facades\Route;
use Symfony\Component\HttpFoundation\Response;
use Symfony\Component\HttpKernel\Exception\HttpExceptionInterface;

return Application::configure(basePath: dirname(__DIR__))
    ->withProviders([AppServiceProvider::class], withBootstrapProviders: false)
    // No web or api groups: no sessions, cookies or APP_KEY.
    ->withRouting(using: function (): void {
        Route::get('/health', HealthController::class);
    })
    ->withMiddleware(function (Middleware $middleware): void {
        $middleware->prepend(LogRequest::class);
        // They rewrite GraphQL variables: a blank search would turn into «no search».
        $middleware->remove([TrimStrings::class, ConvertEmptyStringsToNull::class]);
    })
    ->withExceptions(function (Exceptions $exceptions): void {
        // R11: never the exception message; it can carry SQL bindings or credentials.
        $exceptions->report(function (Throwable $error): void {
            Log::error('unhandled exception', [
                'exception' => $error::class,
                'at' => basename($error->getFile()).':'.$error->getLine(),
            ]);
        })->stop();

        // R14: the client only gets the standard status text, whatever APP_DEBUG says.
        $exceptions->render(function (Throwable $error): JsonResponse {
            $status = $error instanceof HttpExceptionInterface ? $error->getStatusCode() : 500;

            return new JsonResponse(['message' => Response::$statusTexts[$status] ?? 'Error'], $status);
        });
    })
    ->create();
