# Secretos

Aquí **no** se versiona ningún secreto (`.gitignore` ignora todo salvo este README y `generar.sh`), y **los agentes no los crean ni los leen** (lo impiden un hook y los permisos de `.claude/settings.json`).

| Archivo | Lo usa | Notas |
|---|---|---|
| `jwt_signing_key.pem` | `bff` | EC P-256 (ES256) en PKCS#8 |
| `jwt_public_key.pem` | `bio-svc` | Clave pública derivada; `bio-svc` no alcanza el JWKS del `bff` |
| `auth_assertion_signing_key.pem` | `auth-svc` | EC P-256 (ES256) en PKCS#8; firma la aserción de identidad hacia el `bff` (ADR-0012). Solo `auth-svc` la monta |
| `auth_assertion_public_key.pem` | `bff` | Clave pública derivada; el `bff` verifica la aserción. Solo el `bff` la monta |
| `auth_supresion_signing_key.pem` | `auth-svc` | EC P-256 (ES256) en PKCS#8; firma el token de supresión de plantillas (ADR-0019). Solo `auth-svc` la monta |
| `auth_supresion_public_key.pem` | `bio-svc` | Clave pública derivada; solo `bio-svc` la monta |
| `admin_password_inicial` | `auth-svc` | Contraseña del primer administrador (`crear_admin`); debe cambiarse en el primer ingreso |
| `semillas_password_inicial` | `auth-svc` | Contraseña de los usuarios ficticios de prueba (`python -m app.seed_users`); la carga es manual |
| `redis_password` | `bff`, `session-store` | |
| `totp_key` | `auth-svc` | Cifra los secretos TOTP |
| `template_key` | `bio-svc` | AES-256-GCM de plantillas; versionada por `key_id` |
| `smtp_password` | `auth-svc` | Sustituye el valor aleatorio por la contraseña real del SMTP |
| `*_db_password` | cada servicio, su base y su `*-migrate` | |

## Dónde se generan
- **Local / CI:** `bash infra/secrets/generar.sh ./.secrets` (`.secrets/` está en `.gitignore`).
- **Entorno de demostración (extra), VPS:** una sola vez, `bash generar.sh /opt/plataforma/secrets` como `deploy`. Nunca pasan por GitHub Actions. Cuando aparece un secreto nuevo hay que volver a ejecutarlo antes de desplegar (no sobrescribe los existentes); si falta el archivo, el `up` falla.

## Permisos
Directorio `700`, archivos `644`. Compose sin Swarm monta los secretos como bind mount y no permite cambiar su dueño o modo; con `600` los contenedores no root (postgres, node, svc) no podrían leerlos. La protección en el host la da el directorio.

## Rotación
- **JWKS:** genera una clave nueva con otro `kid`, publica ambas, firma con la nueva y retira la vieja tras más de 5 min (la vida del token). Actualiza también `jwt_public_key.pem` de `bio-svc` (admite varias claves: concatena los PEM durante el solapamiento).
- **Supresión `auth-svc` → `bio-svc` (ADR-0019):** borra los dos archivos `auth_supresion_*.pem`, vuelve a ejecutar `generar.sh` y recrea `auth-svc` y `bio-svc` juntos.
- **`template_key`:** nunca se borra una clave en estado `SOLO_DESCIFRADO`.
- **Aserción `auth-svc` → `bff` (ADR-0012):** rotación manual. Borra `auth_assertion_signing_key.pem` y `auth_assertion_public_key.pem` del directorio de secretos, vuelve a ejecutar `generar.sh` para regenerar los dos archivos y reinicia `auth-svc` y `bff` juntos (`docker compose up -d --force-recreate auth-svc bff`). Si solo uno usa la clave nueva, el `bff` rechaza las aserciones (fallo cerrado) hasta que ambos coincidan.
