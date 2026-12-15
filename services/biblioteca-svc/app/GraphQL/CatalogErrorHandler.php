<?php

namespace App\GraphQL;

use Closure;
use GraphQL\Error\Error;
use Illuminate\Auth\Access\AuthorizationException as PolicyDenial;
use Illuminate\Support\Facades\Log;
use Illuminate\Validation\ValidationException;
use Nuwave\Lighthouse\Exceptions\AuthenticationException;
use Nuwave\Lighthouse\Exceptions\AuthorizationException;
use Nuwave\Lighthouse\Execution\ErrorHandler;
use Throwable;

/**
 * The only error handler: every error leaves with message, path and code from the catalogue (R14),
 * and the detail that helps to debug it goes to the log without message or arguments (R11).
 */
final class CatalogErrorHandler implements ErrorHandler
{
    public function __invoke(?Error $error, Closure $next): ?array
    {
        if ($error === null) {
            return $next(null);
        }

        $code = $this->code($error);

        match ($code) {
            'INTERNAL_SERVER_ERROR' => $this->logFailure($error->getPrevious() ?? $error),
            'FORBIDDEN' => Log::warning('access denied', ['field' => implode('.', $error->getPath() ?? [])]),
            default => null,
        };

        return $next(new Error(
            ErrorCatalog::MESSAGES[$code],
            path: $error->getPath(),
            extensions: ['code' => $code],
        ));
    }

    private function code(Error $error): string
    {
        $cause = $error->getPrevious();

        return match (true) {
            $cause instanceof DomainError => $cause->errorCode,
            $cause instanceof PolicyDenial,
            $cause instanceof AuthorizationException,
            $cause instanceof AuthenticationException => 'FORBIDDEN',
            $cause instanceof ValidationException => 'BAD_USER_INPUT',
            // Syntax, validation and variable errors of the operation itself.
            $error->isClientSafe() => 'BAD_USER_INPUT',
            default => 'INTERNAL_SERVER_ERROR',
        };
    }

    private function logFailure(Throwable $failure): void
    {
        $frames = array_map(
            fn (array $frame): string => ($frame['file'] ?? '?').':'.($frame['line'] ?? 0),
            array_slice($failure->getTrace(), 0, 30),
        );

        Log::error('unhandled exception', [
            'exception' => $failure::class,
            'trace' => [$failure->getFile().':'.$failure->getLine(), ...$frames],
        ]);
    }
}
