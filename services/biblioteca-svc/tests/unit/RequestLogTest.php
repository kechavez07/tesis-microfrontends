<?php

namespace Tests\Unit;

use Tests\TestCase;

/** R11: one JSON line per request with a correlation_id and no sensitive data. */
class RequestLogTest extends TestCase
{
    protected function setUp(): void
    {
        parent::setUp();
        $this->captureLogs();
    }

    public function test_r11_takes_the_correlation_id_from_x_request_id(): void
    {
        $this->get('/missing', ['X-Request-Id' => 'req-123']);

        [$line] = $this->logLines();
        $this->assertSame('req-123', $line['correlation_id']);
        $this->assertSame('GET', $line['method']);
        $this->assertSame('/missing', $line['path']);
        $this->assertSame(404, $line['status']);
    }

    public function test_r11_generates_a_correlation_id_when_it_is_missing(): void
    {
        $this->get('/missing');
        $this->get('/missing');

        [$first, $second] = $this->logLines();
        $this->assertNotEmpty($first['correlation_id']);
        $this->assertNotSame($first['correlation_id'], $second['correlation_id']);
    }

    public function test_r11_replaces_an_unsafe_x_request_id(): void
    {
        $this->get('/missing', ['X-Request-Id' => 'bad id "injected"']);

        [$line] = $this->logLines();
        $this->assertMatchesRegularExpression('/^[A-Za-z0-9._-]{1,128}$/', $line['correlation_id']);
        $this->assertStringNotContainsString('injected', $this->rawLogs());
    }

    public function test_r11_never_logs_headers_query_strings_or_bodies(): void
    {
        $this->post('/missing?q=query-value', ['field' => 'body-value'], [
            'Authorization' => 'Bearer header-value',
            'Cookie' => '__Host-sid=cookie-value',
        ]);

        $this->assertNotEmpty($this->logLines());

        foreach (['query-value', 'body-value', 'header-value', 'cookie-value'] as $secret) {
            $this->assertStringNotContainsString($secret, $this->rawLogs());
        }
    }
}
