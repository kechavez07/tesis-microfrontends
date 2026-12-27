<?php

namespace Tests\Support;

use OpenSSLAsymmetricKey;
use RuntimeException;

/**
 * Signs internal tokens the way the bff does (contracts/token-interno/contrato.md).
 * It uses openssl only, so the tests do not depend on the library under test
 * and can also build the tokens a JWT library refuses to sign.
 */
final class InternalTokens
{
    private readonly OpenSSLAsymmetricKey $key;

    public function __construct(public readonly string $kid = 'key-1')
    {
        $this->key = openssl_pkey_new([
            'private_key_type' => OPENSSL_KEYTYPE_EC,
            'curve_name' => 'prime256v1',
        ]) ?: throw new RuntimeException('cannot create an EC key');
    }

    /** @return array<string, string> */
    public function jwk(): array
    {
        $ec = openssl_pkey_get_details($this->key)['ec'];

        return [
            'kty' => 'EC',
            'crv' => 'P-256',
            'x' => self::base64Url(str_pad($ec['x'], 32, "\0", STR_PAD_LEFT)),
            'y' => self::base64Url(str_pad($ec['y'], 32, "\0", STR_PAD_LEFT)),
            'kid' => $this->kid,
            'use' => 'sig',
            'alg' => 'ES256',
        ];
    }

    public function publicPem(): string
    {
        return openssl_pkey_get_details($this->key)['key'];
    }

    /** @return array<string, mixed> */
    public static function claims(array $overrides = []): array
    {
        $now = time();

        return array_merge([
            'iss' => 'https://bff.internal',
            'sub' => '00000000-0000-4000-8000-000000000102',
            'aud' => 'biblioteca-svc',
            'roles' => ['ESTUDIANTE'],
            'amr' => ['pwd', 'otp'],
            'iat' => $now,
            'exp' => $now + 300,
            'jti' => bin2hex(random_bytes(16)),
        ], $overrides);
    }

    /**
     * @param  array<string, mixed>  $claims
     * @param  array<string, mixed>  $header
     */
    public function sign(array $claims, array $header = []): string
    {
        $input = self::signingInput($claims, array_merge($this->header(), $header));

        openssl_sign($input, $der, $this->key, OPENSSL_ALGO_SHA256);

        return $input.'.'.self::base64Url(self::rawSignature($der));
    }

    /** A token with `alg=none` and an empty signature. */
    public function unsigned(array $claims): string
    {
        return self::signingInput($claims, array_merge($this->header(), ['alg' => 'none'])).'.';
    }

    /** The algorithm confusion attack: HS256 keyed with the public key. */
    public function hmacWithPublicKey(array $claims): string
    {
        $input = self::signingInput($claims, array_merge($this->header(), ['alg' => 'HS256']));

        return $input.'.'.self::base64Url(hash_hmac('sha256', $input, $this->publicPem(), true));
    }

    /** @return array<string, string> */
    private function header(): array
    {
        return ['alg' => 'ES256', 'typ' => 'at+jwt', 'kid' => $this->kid];
    }

    private static function signingInput(array $claims, array $header): string
    {
        return self::base64Url(json_encode($header, JSON_THROW_ON_ERROR))
            .'.'.self::base64Url(json_encode($claims, JSON_THROW_ON_ERROR));
    }

    /** JWS wants R||S in 32 bytes each; openssl returns a DER sequence of two integers. */
    private static function rawSignature(string $der): string
    {
        $offset = 2;
        $raw = '';

        for ($i = 0; $i < 2; $i++) {
            $length = ord($der[$offset + 1]);
            $integer = ltrim(substr($der, $offset + 2, $length), "\0");
            $raw .= str_pad($integer, 32, "\0", STR_PAD_LEFT);
            $offset += 2 + $length;
        }

        return $raw;
    }

    private static function base64Url(string $bytes): string
    {
        return rtrim(strtr(base64_encode($bytes), '+/', '-_'), '=');
    }
}
