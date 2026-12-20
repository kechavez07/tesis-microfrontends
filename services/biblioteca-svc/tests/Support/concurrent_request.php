<?php

// One request in its own PHP process and database connection, for the concurrency tests.
// Arguments: the JWKS cache directory, the internal token and the request body.

use Illuminate\Contracts\Http\Kernel;
use Illuminate\Http\Request;
use Symfony\Component\HttpFoundation\Request as SymfonyRequest;

require __DIR__.'/../../vendor/autoload.php';

[, $cachePath, $token, $body] = $argv;

$app = require __DIR__.'/../../bootstrap/app.php';
$kernel = $app->make(Kernel::class);
$kernel->bootstrap();

config(['internal_token.cache_path' => $cachePath, 'logging.default' => 'stderr']);

// createFromBase reads the JSON body, as Request::capture() does under php-fpm.
$response = $kernel->handle(Request::createFromBase(SymfonyRequest::create('/graphql/biblioteca', 'POST', server: [
    'CONTENT_TYPE' => 'application/json',
    'HTTP_ACCEPT' => 'application/json',
    'HTTP_AUTHORIZATION' => "Bearer {$token}",
], content: $body)));

fwrite(STDOUT, $response->getContent());
