<?php

namespace Tests\Unit;

use App\Support\Config\ConfigError;
use App\Support\Config\DatabaseConfig;
use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\TestCase;

/** R12: the service fails closed; R11: errors name the variable, never its value. */
class DatabaseConfigTest extends TestCase
{
    private const PASSWORD = 'unit-test-password-value';

    /** @var list<string> */
    private array $files = [];

    protected function tearDown(): void
    {
        array_map(unlink(...), $this->files);
        parent::tearDown();
    }

    private function secretFile(string $content): string
    {
        $path = tempnam(sys_get_temp_dir(), 'secret');
        file_put_contents($path, $content);

        return $this->files[] = $path;
    }

    /** @return array<string, string> */
    private function validEnv(): array
    {
        return [
            'APP_ENV' => 'production',
            'DB_HOST' => 'biblioteca-db',
            'DB_PORT' => '5432',
            'DB_NAME' => 'biblioteca',
            'DB_USER' => 'biblioteca',
            'DB_PASSWORD_FILE' => $this->secretFile(self::PASSWORD."\n"),
        ];
    }

    private function errorFor(array $env): string
    {
        try {
            DatabaseConfig::fromEnv($env);
        } catch (ConfigError $error) {
            return $error->getMessage();
        }

        $this->fail('Expected a ConfigError.');
    }

    public function test_r12_reads_the_password_from_the_secret_file(): void
    {
        $this->assertSame(
            [
                'host' => 'biblioteca-db',
                'port' => 5432,
                'database' => 'biblioteca',
                'username' => 'biblioteca',
                'password' => self::PASSWORD,
            ],
            DatabaseConfig::fromEnv($this->validEnv()),
        );
    }

    /** @return iterable<string, array{string}> */
    public static function requiredVariables(): iterable
    {
        foreach (['DB_HOST', 'DB_PORT', 'DB_NAME', 'DB_USER', 'DB_PASSWORD_FILE'] as $name) {
            yield $name => [$name];
        }
    }

    #[DataProvider('requiredVariables')]
    public function test_r12_fails_when_a_required_variable_is_missing(string $name): void
    {
        $env = $this->validEnv();
        unset($env[$name]);

        $this->assertStringContainsString($name, $this->errorFor($env));
    }

    #[DataProvider('requiredVariables')]
    public function test_r12_fails_when_a_required_variable_is_blank(string $name): void
    {
        $env = [...$this->validEnv(), $name => '  '];

        $this->assertStringContainsString($name, $this->errorFor($env));
    }

    public function test_r12_fails_when_the_secret_file_does_not_exist(): void
    {
        $env = [...$this->validEnv(), 'DB_PASSWORD_FILE' => '/nonexistent/secret-path'];

        $message = $this->errorFor($env);

        $this->assertStringContainsString('DB_PASSWORD_FILE', $message);
        $this->assertStringNotContainsString('secret-path', $message);
    }

    public function test_r12_fails_when_the_secret_file_is_empty(): void
    {
        $env = [...$this->validEnv(), 'DB_PASSWORD_FILE' => $this->secretFile("\n")];

        $this->assertStringContainsString('DB_PASSWORD_FILE', $this->errorFor($env));
    }

    public function test_r11_an_invalid_port_is_reported_without_its_value(): void
    {
        $env = [...$this->validEnv(), 'DB_PORT' => 'leaked-value'];

        $message = $this->errorFor($env);

        $this->assertStringContainsString('DB_PORT', $message);
        $this->assertStringNotContainsString('leaked-value', $message);
    }

    public function test_r12_accepts_a_clear_password_only_in_the_test_container(): void
    {
        $env = [...$this->validEnv(), 'APP_ENV' => 'testing', 'DB_PASSWORD' => 'clear'];
        unset($env['DB_PASSWORD_FILE']);

        $this->assertSame('clear', DatabaseConfig::fromEnv($env)['password']);
    }

    public function test_r12_refuses_a_clear_password_outside_the_test_container(): void
    {
        $env = [...$this->validEnv(), 'DB_PASSWORD' => 'clear'];
        unset($env['DB_PASSWORD_FILE']);

        $this->assertStringContainsString('DB_PASSWORD_FILE', $this->errorFor($env));
    }

    public function test_r12_the_secret_file_wins_over_a_clear_password(): void
    {
        $env = [...$this->validEnv(), 'APP_ENV' => 'testing', 'DB_PASSWORD' => 'clear'];

        $this->assertSame(self::PASSWORD, DatabaseConfig::fromEnv($env)['password']);
    }
}
