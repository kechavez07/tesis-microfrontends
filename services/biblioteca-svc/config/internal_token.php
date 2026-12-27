<?php

// contracts/token-interno/contrato.md
return [

    'issuer' => 'https://bff.internal',

    'audience' => 'biblioteca-svc',

    'jwks_url' => env('BFF_JWKS_URL', 'http://bff:3000/internal/jwks.json'),

    // /tmp is a tmpfs: the keys stay in memory and survive between php-fpm requests.
    'cache_path' => '/tmp/jwks',

    'cache_ttl' => 300,

    // Minimum seconds between two downloads caused by an unknown kid.
    'refresh_interval' => 30,

];
