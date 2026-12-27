<?php

namespace App\Support\Logging;

use Monolog\Formatter\FormatterInterface;
use Monolog\LogRecord;
use Throwable;

final class JsonLineFormatter implements FormatterInterface
{
    public function format(LogRecord $record): string
    {
        // Exception messages may carry SQL bindings or credentials: keep the class only (R11).
        $fields = array_map(
            fn (mixed $value): mixed => $value instanceof Throwable ? $value::class : $value,
            $record->context,
        );

        return JsonLine::encode(
            strtolower($record->level->getName()),
            $record->message,
            $record->extra['correlation_id'] ?? null,
            $fields,
        );
    }

    /** @param array<LogRecord> $records */
    public function formatBatch(array $records): string
    {
        return implode('', array_map($this->format(...), $records));
    }
}
