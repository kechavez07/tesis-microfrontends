<?php

namespace App\Support\Config;

/** The single place that reads database settings. Fails closed (R12). */
final class DatabaseConfig
{
    /**
     * @param  array<string, string>  $env
     * @return array{host: string, port: int, database: string, username: string, password: string}
     */
    public static function fromEnv(array $env): array
    {
        return [
            'host' => self::required($env, 'DB_HOST'),
            'port' => self::port($env, 'DB_PORT'),
            'database' => self::required($env, 'DB_NAME'),
            'username' => self::required($env, 'DB_USER'),
            'password' => self::password($env),
        ];
    }

    /** @param array<string, string> $env */
    private static function required(array $env, string $name): string
    {
        $value = trim($env[$name] ?? '');

        if ($value === '') {
            throw new ConfigError("{$name} is required");
        }

        return $value;
    }

    /** @param array<string, string> $env */
    private static function port(array $env, string $name): int
    {
        $value = self::required($env, $name);

        if (! ctype_digit($value) || (int) $value < 1 || (int) $value > 65535) {
            throw new ConfigError("{$name} must be a port number");
        }

        return (int) $value;
    }

    /**
     * The password comes from a file (R12). Only the CI test container passes it in clear.
     *
     * @param  array<string, string>  $env
     */
    private static function password(array $env): string
    {
        if (($env['APP_ENV'] ?? '') === 'testing' && ! isset($env['DB_PASSWORD_FILE']) && ($env['DB_PASSWORD'] ?? '') !== '') {
            return $env['DB_PASSWORD'];
        }

        $path = self::required($env, 'DB_PASSWORD_FILE');

        if (! is_file($path) || ! is_readable($path)) {
            throw new ConfigError('DB_PASSWORD_FILE points to a file that cannot be read');
        }

        $content = trim((string) file_get_contents($path));

        if ($content === '') {
            throw new ConfigError('DB_PASSWORD_FILE points to an empty file');
        }

        return $content;
    }
}
