<?php

use GraphQL\Validator\Rules\DisableIntrospection;
use GraphQL\Validator\Rules\QueryComplexity;
use GraphQL\Validator\Rules\QueryDepth;

// Lighthouse merges this file over its defaults one top-level key at a time.
return [

    // No GraphQL endpoint until the schema and the token middleware exist.
    'route' => false,

    // R15: introspection is always off.
    'security' => [
        'max_query_complexity' => QueryComplexity::DISABLED,
        'max_query_depth' => QueryDepth::DISABLED,
        'disable_introspection' => DisableIntrospection::ENABLED,
    ],

];
