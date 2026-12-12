<?php

use App\Support\Logging\JsonLineFormatter;
use Monolog\Handler\StreamHandler;

// The file system is read-only in production: everything goes to stderr.
return [

    'default' => 'stderr',

    'channels' => [
        'stderr' => [
            'driver' => 'monolog',
            'level' => 'info',
            'handler' => StreamHandler::class,
            'handler_with' => ['stream' => 'php://stderr'],
            'formatter' => JsonLineFormatter::class,
        ],
        'emergency' => [
            'path' => 'php://stderr',
        ],
    ],

];
