<?php

namespace Tests\Unit;

use PHPUnit\Framework\TestCase;

/** R12: the container entrypoint runs this check before anything listens. */
class CheckConfigTest extends TestCase
{
    /**
     * @param  array<string, string>  $env
     * @return array{int, string}
     */
    private function checkConfig(array $env): array
    {
        $process = proc_open(
            [PHP_BINARY, dirname(__DIR__, 2).'/bin/check-config.php'],
            [1 => ['pipe', 'w'], 2 => ['pipe', 'w']],
            $pipes,
            env_vars: $env,
        );
        $output = stream_get_contents($pipes[1]).stream_get_contents($pipes[2]);

        return [proc_close($process), $output];
    }

    private const ENV = [
        'APP_ENV' => 'testing',
        'DB_HOST' => 'biblioteca-db',
        'DB_PORT' => '5432',
        'DB_NAME' => 'biblioteca',
        'DB_USER' => 'biblioteca',
        'DB_PASSWORD' => 'process-test-value',
    ];

    public function test_r12_exits_with_zero_when_the_configuration_is_complete(): void
    {
        [$code, $output] = $this->checkConfig(self::ENV);

        $this->assertSame(0, $code, $output);
        $this->assertSame('', $output);
    }

    public function test_r12_exits_with_an_error_that_names_the_variable_in_json(): void
    {
        $env = self::ENV;
        unset($env['DB_HOST']);

        [$code, $output] = $this->checkConfig($env);

        $this->assertNotSame(0, $code);
        $line = json_decode(trim($output), true);
        $this->assertSame('error', $line['level'] ?? null, $output);
        $this->assertNotEmpty($line['correlation_id']);
        $this->assertStringContainsString('DB_HOST', $line['message']);
        $this->assertStringNotContainsString('process-test-value', $output);
    }
}
