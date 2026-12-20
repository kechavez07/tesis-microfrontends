"""Cliente de `bio-svc` para suprimir plantillas (`contracts/openapi/auth-bio.yaml`)."""

import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime

TIMEOUT_S = 3


class HttpBioClient:
    """`DELETE /plantillas/{usuario_ref}?creadas_antes=…` con el token interno reenviado."""

    def __init__(self, base_url: str, *, timeout_s: float = TIMEOUT_S) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout_s = timeout_s

    def delete_templates(
        self, user_id: uuid.UUID, *, before: datetime, token: str, correlation_id: uuid.UUID
    ) -> bool:
        """`True` solo si `bio-svc` confirma con 204. Un fallo de red lanza `OSError`."""
        query = urllib.parse.urlencode({"creadas_antes": before.isoformat()})
        request = urllib.request.Request(  # noqa: S310 - la URL base se valida al configurar
            f"{self._base_url}/plantillas/{user_id}?{query}",
            method="DELETE",
            headers={"Authorization": f"Bearer {token}", "X-Request-Id": str(correlation_id)},
        )
        try:
            with urllib.request.urlopen(request, timeout=self._timeout_s) as response:  # noqa: S310
                return response.status == 204
        except urllib.error.HTTPError:
            return False  # 4xx/5xx: no confirmó la supresión
