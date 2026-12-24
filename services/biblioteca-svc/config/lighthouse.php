<?php

use App\GraphQL\CatalogErrorHandler;
use App\Http\Middleware\AuthenticateInternalToken;
use GraphQL\Error\DebugFlag;
use GraphQL\Validator\Rules\DisableIntrospection;
use GraphQL\Validator\Rules\QueryComplexity;
use GraphQL\Validator\Rules\QueryDepth;
use Nuwave\Lighthouse\Http\Middleware\AcceptJson;
use Nuwave\Lighthouse\Schema\Directives\DropArgsDirective;
use Nuwave\Lighthouse\Schema\Directives\RenameArgsDirective;
use Nuwave\Lighthouse\Schema\Directives\SanitizeDirective;
use Nuwave\Lighthouse\Schema\Directives\SpreadDirective;
use Nuwave\Lighthouse\Schema\Directives\TransformArgsDirective;
use Nuwave\Lighthouse\Validation\ValidateDirective;

// Lighthouse merges this file over its defaults one top-level key at a time.
return [

    // R6: a single path, the one the bff calls (/graphql/biblioteca is only its public route),
    // and nothing runs before the internal token is verified (R4).
    'route' => [
        'uri' => '/graphql',
        'name' => 'graphql',
        'middleware' => [AcceptJson::class, AuthenticateInternalToken::class],
    ],

    'guards' => ['internal'],

    // R14: replaces the default handlers, so nothing else shapes an error.
    'error_handlers' => [CatalogErrorHandler::class],

    // The file system is read-only in production: no caches on disk.
    'schema_cache' => [
        'enable' => false,
        'path' => base_path('bootstrap/cache/lighthouse-schema.php'),
    ],

    'query_cache' => [
        'enable' => false,
        'mode' => 'store',
        'opcache_path' => base_path('bootstrap/cache'),
        'store' => null,
        'ttl' => 0,
    ],

    // The bff only forwards query, variables and operationName.
    'persisted_queries' => false,

    // R14: no debug messages or traces in any environment.
    'debug' => DebugFlag::NONE,

    // The defaults also trim strings and turn "" into null, which would hide bad input.
    'field_middleware' => [
        SanitizeDirective::class,
        ValidateDirective::class,
        TransformArgsDirective::class,
        SpreadDirective::class,
        RenameArgsDirective::class,
        DropArgsDirective::class,
    ],

    // R15: introspection is always off.
    'security' => [
        'max_query_complexity' => QueryComplexity::DISABLED,
        'max_query_depth' => QueryDepth::DISABLED,
        'disable_introspection' => DisableIntrospection::ENABLED,
    ],

];
