<?php

namespace Tests\Unit;

use Illuminate\Support\Facades\Route;
use RuntimeException;
use Tests\TestCase;

/** R14: errors are generic for the client; R11: logs carry no exception message. */
class ErrorResponseTest extends TestCase
{
    protected function setUp(): void
    {
        parent::setUp();
        $this->captureLogs();
    }

    public function test_r14_an_unknown_route_does_not_echo_the_path(): void
    {
        $response = $this->get('/does-not-exist');

        $response->assertNotFound();
        $this->assertSame('{"message":"Not Found"}', $response->getContent());
    }

    public function test_r14_an_unhandled_exception_returns_a_generic_error(): void
    {
        config(['app.debug' => true]);
        Route::get('/boom', fn () => throw new RuntimeException('internal-detail'));

        $response = $this->get('/boom');

        $response->assertInternalServerError();
        $this->assertSame('{"message":"Internal Server Error"}', $response->getContent());
    }

    public function test_r11_an_unhandled_exception_is_logged_without_its_message(): void
    {
        Route::get('/boom', fn () => throw new RuntimeException('internal-detail'));

        $this->get('/boom', ['X-Request-Id' => 'req-500']);

        [$error] = $this->logLines();
        $this->assertSame('error', $error['level']);
        $this->assertSame('req-500', $error['correlation_id']);
        $this->assertSame(RuntimeException::class, $error['exception']);
        $this->assertStringNotContainsString('internal-detail', $this->rawLogs());
    }
}
