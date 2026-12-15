<?php

use App\Support\Config\DatabaseConfig;

// Do not run `config:cache`: it would write the password to disk.
return [

    'default' => 'pgsql',

    'connections' => [
        'pgsql' => [
            'driver' => 'pgsql',
            ...DatabaseConfig::fromEnv(getenv()),
            'charset' => 'utf8',
            'prefix' => '',
            'search_path' => 'public',
            // Dates are written in UTC whatever the server's time zone is.
            'timezone' => 'UTC',
            // Connect timeout in seconds, so /health answers 503 quickly.
            'options' => [PDO::ATTR_TIMEOUT => 3],
        ],
    ],

];
