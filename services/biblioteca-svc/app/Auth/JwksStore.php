<?php

namespace App\Auth;

use Firebase\JWT\JWK;
use Firebase\JWT\Key;
use Illuminate\Support\Facades\File;
use Illuminate\Support\Facades\Http;

/** The bff public keys, cached in a file because php-fpm keeps no memory between requests. */
final class JwksStore
{
    /** The key for this kid, or null. An unknown kid refreshes the cache at most once. */
    public function key(string $kid): ?Key
    {
        $jwks = $this->cached();

        if ($jwks === null) {
            return $this->find($this->download(), $kid);
        }

        return $this->find($jwks, $kid)
            ?? ($this->mayRefresh() ? $this->find($this->download(), $kid) : null);
    }

    /** @param list<mixed> $jwks */
    private function find(array $jwks, string $kid): ?Key
    {
        foreach ($jwks as $jwk) {
            if (($jwk['kid'] ?? null) === $kid && ($jwk['kty'] ?? null) === 'EC' && ($jwk['crv'] ?? null) === 'P-256') {
                // The algorithm is ours, never the one the document or the token claims.
                return JWK::parseKey(['alg' => 'ES256'] + $jwk);
            }
        }

        return null;
    }

    /** @return list<mixed>|null */
    private function cached(): ?array
    {
        $file = $this->path('jwks.json');

        if (! $this->isYoungerThan($file, (int) config('internal_token.cache_ttl'))) {
            return null;
        }

        $jwks = json_decode((string) file_get_contents($file), true);

        return is_array($jwks) ? $jwks : null;
    }

    /** @return list<mixed> */
    private function download(): array
    {
        $jwks = Http::connectTimeout(2)->timeout(3)
            ->get(config('internal_token.jwks_url'))
            ->throw()
            ->json('keys');

        if (! is_array($jwks)) {
            throw new InvalidToken('jwks_unavailable');
        }

        File::ensureDirectoryExists(config('internal_token.cache_path'), 0700);
        File::replace($this->path('jwks.json'), json_encode($jwks, JSON_THROW_ON_ERROR));

        return $jwks;
    }

    /** Rate limit, so a flood of unknown kids cannot hammer the bff. */
    private function mayRefresh(): bool
    {
        $marker = $this->path('refreshed');

        if ($this->isYoungerThan($marker, (int) config('internal_token.refresh_interval'))) {
            return false;
        }

        touch($marker);

        return true;
    }

    private function isYoungerThan(string $file, int $seconds): bool
    {
        clearstatcache(true, $file);

        return is_file($file) && time() - filemtime($file) < $seconds;
    }

    private function path(string $name): string
    {
        return config('internal_token.cache_path').'/'.$name;
    }
}
