<?php

namespace Tests;

use Illuminate\Foundation\Testing\TestCase as BaseTestCase;
use Illuminate\Support\Facades\Log;

abstract class TestCase extends BaseTestCase
{
    private ?string $logFile = null;

    protected function tearDown(): void
    {
        if ($this->logFile !== null) {
            unlink($this->logFile);
            $this->logFile = null;
        }

        parent::tearDown();
    }

    /** Points the configured stderr channel at a file, keeping its real formatter. */
    protected function captureLogs(): void
    {
        $this->logFile = tempnam(sys_get_temp_dir(), 'log');

        config([
            'logging.default' => 'stderr',
            'logging.channels.stderr.handler_with.stream' => $this->logFile,
        ]);
        Log::forgetChannel('stderr');
    }

    protected function rawLogs(): string
    {
        return (string) file_get_contents($this->logFile);
    }

    /** @return list<array<string, mixed>> */
    protected function logLines(): array
    {
        return array_map(
            fn (string $line): array => json_decode($line, true, flags: JSON_THROW_ON_ERROR),
            array_values(array_filter(explode("\n", $this->rawLogs()))),
        );
    }
}
