<?php

use App\Support\Config\ConfigError;
use App\Support\Config\DatabaseConfig;
use App\Support\Logging\JsonLine;

require __DIR__.'/../vendor/autoload.php';

try {
    DatabaseConfig::fromEnv(getenv());
} catch (ConfigError $error) {
    file_put_contents('php://stderr', JsonLine::encode('error', $error->getMessage()));
    exit(1);
}
