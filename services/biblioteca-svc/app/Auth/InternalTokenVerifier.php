<?php

namespace App\Auth;

use Firebase\JWT\JWT;
use Illuminate\Support\Str;
use Throwable;

/** Every check of contracts/token-interno/contrato.md, «Validación obligatoria». Fails closed. */
final class InternalTokenVerifier
{
    private const LEEWAY = 30;

    private const MAX_LIFETIME = 300;

    public function __construct(private readonly JwksStore $keys) {}

    public function verify(?string $token): Identity
    {
        try {
            return $this->identity($this->claims((string) $token));
        } catch (InvalidToken $invalid) {
            throw $invalid;
        } catch (Throwable) {
            throw new InvalidToken('unverifiable');
        }
    }

    private function claims(string $token): object
    {
        $header = json_decode(JWT::urlsafeB64Decode(explode('.', $token)[0]), true);

        $this->require(($header['alg'] ?? null) === 'ES256', 'algorithm');
        $this->require(($header['typ'] ?? null) === 'at+jwt', 'type');
        $this->require(is_string($header['kid'] ?? null), 'kid');

        $key = $this->keys->key($header['kid']);
        $this->require($key !== null, 'unknown_kid');

        JWT::$leeway = self::LEEWAY;

        return JWT::decode($token, $key);
    }

    private function identity(object $claims): Identity
    {
        $iat = $claims->iat ?? null;
        $exp = $claims->exp ?? null;
        $sub = $claims->sub ?? null;
        $roles = $claims->roles ?? null;

        $this->require(($claims->iss ?? null) === config('internal_token.issuer'), 'issuer');
        $this->require(($claims->aud ?? null) === config('internal_token.audience'), 'audience');
        $this->require(is_int($iat) && is_int($exp) && $exp - $iat <= self::MAX_LIFETIME, 'lifetime');
        $this->require(is_string($claims->jti ?? null) && $claims->jti !== '', 'jti');
        // `sub=bff` is only valid on POST /password of auth-svc (TOK-016).
        $this->require(is_string($sub) && Str::isUuid($sub), 'subject');
        $this->require(is_array($roles) && array_filter($roles, is_string(...)) === $roles, 'roles');

        return new Identity($sub, $roles);
    }

    private function require(bool $condition, string $reason): void
    {
        if (! $condition) {
            throw new InvalidToken($reason);
        }
    }
}
