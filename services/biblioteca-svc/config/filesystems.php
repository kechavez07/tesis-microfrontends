<?php

return [

    'disks' => [
        // `serve` would publish a /storage/{path} route.
        'local' => [
            'driver' => 'local',
            'root' => storage_path('app/private'),
            'serve' => false,
        ],
    ],

];
