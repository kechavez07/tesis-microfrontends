"""TOTP RFC 6238 (HMAC-SHA1, 6 dígitos, paso de 30 s, ventana ±1)."""

import base64
import hmac
import re

import pyotp

STEP_S = 30
WINDOW = 1
_CODE = re.compile(r"[0-9]{6}")  # solo ASCII: `\d` aceptaría otros dígitos Unicode


def matching_step(secret: bytes, code: str, now: float) -> int | None:
    """Paso (contador) al que corresponde `code` en la ventana ±1, o `None`.

    Devuelve el paso, no un booleano: el anti-replay guarda el último usado (AUT-008).
    Compara siempre los tres candidatos, sin salir al primer acierto.
    """
    if not _CODE.fullmatch(code):
        return None
    totp = pyotp.TOTP(base64.b32encode(secret).decode())
    current = int(now // STEP_S)
    matched = None
    for step in range(current - WINDOW, current + WINDOW + 1):
        if hmac.compare_digest(totp.generate_otp(step), code) and matched is None:
            matched = step
    return matched
