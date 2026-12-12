<?php

namespace App\Support\Logging;

/** One log entry per line, always with a correlation_id (R11). */
final class JsonLine
{
    /** @param array<string, mixed> $fields */
    public static function encode(string $level, string $message, ?string $correlationId = null, array $fields = []): string
    {
        // The array union keeps the reserved keys even if a field reuses their name.
        $entry = [
            'time' => gmdate('Y-m-d\TH:i:s\Z'),
            'level' => $level,
            'correlation_id' => $correlationId ?? bin2hex(random_bytes(16)),
            'message' => $message,
        ] + $fields;

        return json_encode($entry, JSON_UNESCAPED_SLASHES | JSON_INVALID_UTF8_SUBSTITUTE | JSON_PARTIAL_OUTPUT_ON_ERROR)."\n";
    }
}
