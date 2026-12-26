"""Logs JSON por la salida estándar (R11): solo campos elegidos, nunca cuerpos ni cabeceras."""

import json
import sys
from datetime import UTC, datetime


def log(event: str, *, correlation_id: object = None, **fields: object) -> None:
    record = {
        "ts": datetime.now(UTC).isoformat(),
        "service": "auth-svc",
        "event": event,
        "correlation_id": str(correlation_id) if correlation_id else None,
        **fields,
    }
    print(json.dumps(record), file=sys.stdout, flush=True)
