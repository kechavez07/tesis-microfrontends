<?php

namespace App\Support\Config;

use RuntimeException;

/** Its message names the offending variable and never includes a value (R11). */
final class ConfigError extends RuntimeException {}
