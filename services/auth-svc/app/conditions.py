"""Condiciones vigentes del consentimiento biométrico (D10): un archivo versionado en la imagen.

Cada versión es un archivo `app/condiciones/<versión>.txt`; `CURRENT_VERSION` elige la vigente.
Publicar una versión nueva es añadir el archivo y cambiar esa constante. Si falta, el servicio
no arranca (fallo cerrado).
"""

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

CURRENT_VERSION = "1.0"
_DIRECTORY = Path(__file__).parent / "condiciones"


@dataclass(frozen=True)
class Conditions:
    version: str
    text: str


@lru_cache(maxsize=1)
def current() -> Conditions:
    text = (_DIRECTORY / f"{CURRENT_VERSION}.txt").read_text(encoding="utf-8").strip()
    if not text:
        raise RuntimeError(f"las condiciones {CURRENT_VERSION} están vacías")
    return Conditions(CURRENT_VERSION, text)
