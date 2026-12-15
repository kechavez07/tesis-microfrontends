<?php

namespace Tests\Unit;

use Illuminate\Support\Facades\File;
use Illuminate\Support\Facades\Http;
use Illuminate\Testing\TestResponse;
use PHPUnit\Framework\Attributes\DataProvider;
use Tests\Support\InternalTokens;
use Tests\TestCase;

/** R4: every request to /graphql/biblioteca carries a valid internal token, or gets a 401. */
class InternalTokenTest extends TestCase
{
    private const JWKS_URL = 'http://bff:3000/internal/jwks.json';

    private InternalTokens $bff;

    /** @var list<array<string, string>> */
    private array $publishedKeys;

    private string $cachePath;

    protected function setUp(): void
    {
        parent::setUp();

        $this->bff = new InternalTokens;
        $this->publishedKeys = [$this->bff->jwk()];
        $this->cachePath = sys_get_temp_dir().'/jwks-'.bin2hex(random_bytes(8));
        $this->fakeBff();
    }

    protected function tearDown(): void
    {
        File::deleteDirectory($this->cachePath);

        parent::tearDown();
    }

    private function fakeBff(): void
    {
        config([
            'internal_token.jwks_url' => self::JWKS_URL,
            'internal_token.cache_path' => $this->cachePath,
        ]);
        Http::preventStrayRequests();
        Http::fake([self::JWKS_URL => fn () => Http::response(['keys' => $this->publishedKeys])]);
    }

    /** @param array<string, string> $headers */
    private function askBiblioteca(?string $token, array $headers = []): TestResponse
    {
        if ($token !== null) {
            $headers['Authorization'] = "Bearer {$token}";
        }

        return $this->postJson('/graphql/biblioteca', ['query' => '{ __typename }'], $headers);
    }

    private function assertRejected(TestResponse $response): void
    {
        $response->assertUnauthorized();
        $this->assertSame('{"message":"Unauthorized"}', $response->getContent());
    }

    public function test_a_valid_token_reaches_the_graphql_endpoint(): void
    {
        $response = $this->askBiblioteca($this->bff->sign(InternalTokens::claims()));

        $response->assertOk();
        $this->assertSame('Query', $response->json('data.__typename'));
    }

    /** @return iterable<string, array{array<string, mixed>}> */
    public static function rejectedClaims(): iterable
    {
        $now = time();

        yield '[TOK-003] audience of another service' => [['aud' => 'academico-svc']];
        yield '[TOK-003] audience as a list' => [['aud' => ['biblioteca-svc', 'academico-svc']]];
        yield '[TOK-005] expired beyond the clock tolerance' => [['iat' => $now - 340, 'exp' => $now - 40]];
        yield 'lifetime over 300 seconds' => [['iat' => $now, 'exp' => $now + 301]];
        yield 'another issuer' => [['iss' => 'https://auth.internal']];
        yield '[TOK-016] sub=bff outside the password call' => [['sub' => 'bff', 'roles' => []]];
        yield 'sub that is not a UUID' => [['sub' => 'admin']];
        yield 'roles that is not a list' => [['roles' => 'ESTUDIANTE']];
        yield 'no subject' => [['sub' => null]];
        yield 'no expiry' => [['exp' => null]];
        yield 'no issue time' => [['iat' => null]];
        yield 'no token id' => [['jti' => null]];
    }

    /** [TOK-005] */
    public function test_tok_005_an_expiry_inside_the_clock_tolerance_is_accepted(): void
    {
        $now = time();

        $this->askBiblioteca($this->bff->sign(InternalTokens::claims(['iat' => $now - 300, 'exp' => $now - 10])))
            ->assertOk();
    }

    public function test_the_jwks_is_downloaded_again_after_five_minutes(): void
    {
        $this->askBiblioteca($this->bff->sign(InternalTokens::claims()))->assertOk();
        touch($this->cachePath.'/jwks.json', time() - 301);

        $this->askBiblioteca($this->bff->sign(InternalTokens::claims()))->assertOk();

        Http::assertSentCount(2);
    }

    public function test_an_expired_cache_is_not_trusted_when_the_bff_is_down(): void
    {
        $this->askBiblioteca($this->bff->sign(InternalTokens::claims()))->assertOk();
        touch($this->cachePath.'/jwks.json', time() - 301);
        config(['internal_token.jwks_url' => 'http://bff:3000/internal/missing.json']);
        Http::fake(['http://bff:3000/internal/missing.json' => Http::response('', 503)]);

        $this->assertRejected($this->askBiblioteca($this->bff->sign(InternalTokens::claims())));
    }

    public function test_a_corrupt_cache_file_is_replaced(): void
    {
        File::ensureDirectoryExists($this->cachePath);
        File::put($this->cachePath.'/jwks.json', '{not json');

        $this->askBiblioteca($this->bff->sign(InternalTokens::claims()))->assertOk();

        Http::assertSentCount(1);
    }

    #[DataProvider('rejectedClaims')]
    public function test_a_token_with_a_bad_claim_is_rejected(array $overrides): void
    {
        $this->assertRejected($this->askBiblioteca($this->bff->sign(InternalTokens::claims($overrides))));
    }

    /** [TOK-004] */
    public function test_tok_004_alg_none_is_rejected(): void
    {
        $this->assertRejected($this->askBiblioteca($this->bff->unsigned(InternalTokens::claims())));
    }

    /** [TOK-004] */
    public function test_tok_004_hs256_signed_with_the_public_key_is_rejected(): void
    {
        $this->assertRejected($this->askBiblioteca($this->bff->hmacWithPublicKey(InternalTokens::claims())));
    }

    public function test_another_token_type_is_rejected(): void
    {
        $this->assertRejected($this->askBiblioteca($this->bff->sign(InternalTokens::claims(), ['typ' => 'JWT'])));
    }

    public function test_a_signature_from_another_key_with_the_same_kid_is_rejected(): void
    {
        $intruder = new InternalTokens($this->bff->kid);

        $this->assertRejected($this->askBiblioteca($intruder->sign(InternalTokens::claims())));
    }

    public function test_a_request_without_a_token_is_rejected(): void
    {
        $this->assertRejected($this->askBiblioteca(null));
        $this->assertRejected($this->askBiblioteca('not-a-jwt'));
    }

    /** [TOK-007] */
    public function test_tok_007_identity_headers_are_ignored(): void
    {
        $this->assertRejected($this->askBiblioteca(null, [
            'X-User-Id' => '00000000-0000-4000-8000-000000000102',
            'X-Roles' => 'ESTUDIANTE',
        ]));
    }

    /** [TOK-006] */
    public function test_tok_006_an_unknown_kid_downloads_the_jwks_once_and_is_rejected(): void
    {
        $unknown = (new InternalTokens('key-unknown'))->sign(InternalTokens::claims());

        $this->assertRejected($this->askBiblioteca($unknown));
        Http::assertSentCount(1);

        // Refreshes are rate limited: a flood of unknown kids must not hammer the bff.
        $this->askBiblioteca($unknown);
        $this->askBiblioteca($unknown);
        $this->assertLessThanOrEqual(2, Http::recorded()->count());
    }

    /** [TOK-006] */
    public function test_tok_006_a_rotated_key_is_picked_up_by_refreshing_the_jwks(): void
    {
        $this->askBiblioteca($this->bff->sign(InternalTokens::claims()))->assertOk();

        $next = new InternalTokens('key-2');
        $this->publishedKeys[] = $next->jwk();

        $this->askBiblioteca($next->sign(InternalTokens::claims()))->assertOk();
        Http::assertSentCount(2);
    }

    /** php-fpm boots the application on every request: the cache has to outlive it. */
    public function test_the_jwks_stays_cached_between_requests(): void
    {
        $this->askBiblioteca($this->bff->sign(InternalTokens::claims()))->assertOk();

        $this->refreshApplication();
        $this->fakeBff();

        $this->askBiblioteca($this->bff->sign(InternalTokens::claims()))->assertOk();
        Http::assertSentCount(0);
    }

    public function test_it_fails_closed_when_the_jwks_cannot_be_downloaded(): void
    {
        config(['internal_token.jwks_url' => 'http://bff:3000/internal/missing.json']);
        Http::fake(['http://bff:3000/internal/missing.json' => Http::response('', 503)]);

        $this->assertRejected($this->askBiblioteca($this->bff->sign(InternalTokens::claims())));
    }

    /** R11: the rejection is audited with the correlation id and without the token. */
    public function test_r11_a_rejection_is_audited_without_the_token(): void
    {
        $this->captureLogs();
        $token = $this->bff->sign(InternalTokens::claims(['aud' => 'academico-svc']));

        $this->askBiblioteca($token, ['X-Request-Id' => 'req-401']);

        $events = array_values(array_filter(
            $this->logLines(),
            fn (array $line): bool => $line['message'] === 'token rejected',
        ));
        $this->assertCount(1, $events);
        $this->assertSame('req-401', $events[0]['correlation_id']);
        foreach (explode('.', $token) as $segment) {
            $this->assertStringNotContainsString($segment, $this->rawLogs());
        }
    }
}
