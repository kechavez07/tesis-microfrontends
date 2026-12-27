# auth-svc — identidad, factores y bloqueos

**Stack:** Python 3.12 + FastAPI + SQLAlchemy 2 + Alembic + `argon2-cffi` + `pyotp` + PostgreSQL (`auth-db`).
**Subagente:** `auth-python`. **Contratos:** `contracts/openapi/auth-svc.yaml`, `contracts/openapi/bff-auth.yaml`, `contracts/openapi/auth-bio.yaml`, `contracts/token-interno/contrato.md` (`aud=auth-svc`).
**Redes:** `net-app`, `net-bio`, `net-data-auth`, `net-egress` (solo SMTP).

## Responsabilidad
Usuarios, Argon2id, TOTP, roles y permisos, `estado_bloqueo`, `intento_autenticacion`, `consentimiento_biometrico`, `auditoria`; orquesta el segundo factor hacia `bio-svc`; emite la aserción `{sub, roles, amr, auth_time}` al `bff`; notificaciones SMTP.

## Reglas locales
- Verificación Argon2id en tiempo constante; si el usuario no existe, verificar contra un hash ficticio para igualar tiempos.
- Respuesta uniforme ante cuenta inexistente, bloqueada o contraseña incorrecta.
- TOTP RFC 6238, ventana ±1 paso, anti-replay con `ultimo_paso_usado`. Secreto cifrado con `key_id`.
- Contadores: 5 fallos faciales consecutivos → `bloqueado_hasta = now()+30 s`; 50 acumulados → `biometria_deshabilitada = true` + correo.
- Cambio de contraseña exige la actual y revoca todas las sesiones.
- `bio-svc` solo devuelve `{pad_ok, reto_ok, match, puntaje}`; nunca pedir ni guardar embeddings.
- `FastAPI(docs_url=None, redoc_url=None, openapi_url=None)` en producción; `DEBUG` desactivado.
- Secretos desde `/run/secrets/*`; arranque falla si falta uno.
- `auditoria` es solo inserción.
- Como máximo `ARGON2_CONCURRENCIA` verificaciones Argon2id a la vez (opcional, entre 1 y 16, fuera de rango no arranca; por defecto `min(os.cpu_count() or 2, 4)`); sin hueco en 2 s, 503 `servicio_no_disponible`.

## Comandos
Contrato común (no cambies los nombres de los objetivos: el CI los llama):
`make lint` · `make test-unit` · `make migrate` · `make test-integration` · `make test-contract` · `make ci`.
Verificación igual al CI: `docker build --target test -t t . && docker run --rm --network host -e DB_HOST=… -e DB_PORT=… -e DB_NAME=… -e DB_USER=… -e DB_PASSWORD=… t make ci`.

Primer administrador (AUT-024, AUT-025): `python -m app.crear_admin --email <correo>`; lee la contraseña temporal de `ADMIN_PASSWORD_INICIAL_FILE` (por defecto `/run/secrets/admin_password_inicial`, 12–256 caracteres), es idempotente y nunca asciende a un usuario que ya existe. Semillas de demostración: `python -m app.seed_users`.

Ciclo TDD rápido (local): `python -m venv .venv && . .venv/bin/activate && pip install -r requirements-dev.txt` y luego `pytest tests/unit -x`.

## Configuración de base de datos
Lee `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER` y la contraseña **solo** de `DB_PASSWORD_FILE`; `DATABASE_URL` se ignora. Mientras el CI entregue `DB_PASSWORD`, `make` la pasa a un fichero temporal. Lo mismo para la app y para su migración (`<svc>-migrate`). Nunca un valor por defecto.

`BIO_SVC_URL` (opcional, `http://bio-svc:8000` por defecto, solo http/https): `bio-svc` para los retos, la verificación y el enrolamiento (`/face/*`) y para `DELETE /plantillas/{usuario_ref}` al revocar el consentimiento. La captura se analiza en memoria con `email.parser`: no uses `File`/`Form` de FastAPI, que vuelcan a disco (R8). Las supresiones sin confirmar se reintentan cada `SUPRESION_REINTENTO_S` (opcional, 1–3600, 60 por defecto) con un token de supresión firmado con la clave de `AUTH_SUPRESION_SIGNING_KEY_FILE` (por defecto `/run/secrets/auth_supresion_signing_key`; sin ella no arranca; ADR-0019). Las condiciones vigentes son un archivo versionado de la imagen (`app/condiciones/<versión>.txt`, versión elegida en `app/conditions.py`).

## Tests obligatorios
Enumeración (mismo mensaje y tiempo comparable) · bloqueo 5 → 30 s · deshabilitación a los 50 · TOTP reutilizado rechazado · cambio de contraseña sin la actual rechazado · casos de `contracts/token-interno/contrato.md`.
