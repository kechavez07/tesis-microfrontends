# Secretos

Aquí **no** se versiona ningún secreto (`.gitignore` ignora todo salvo este README y `generar.sh`), y **los agentes no los crean ni los leen** (lo impiden un hook y los permisos de `.claude/settings.json`).

| Archivo | Lo usa | Notas |
|---|---|---|
| `jwt_signing_key.pem` | `bff` | EC P-256 (ES256) en PKCS#8 |
| `jwt_public_key.pem` | `bio-svc` | Clave pública derivada; `bio-svc` no alcanza el JWKS del `bff` |
| `redis_password` | `bff`, `session-store` | |
| `totp_key` | `auth-svc` | Cifra los secretos TOTP |
| `template_key` | `bio-svc` | AES-256-GCM de plantillas; versionada por `key_id` |
| `smtp_password` | `auth-svc` | Sustituye el valor aleatorio por la contraseña real del SMTP |
| `*_db_password` | cada servicio, su base y su `*-migrate` | |

## Dónde se generan
- **Local / CI:** `bash infra/secrets/generar.sh ./.secrets` (`.secrets/` está en `.gitignore`).
- **VPS:** una sola vez, `bash generar.sh /opt/plataforma/secrets` como `deploy`. Nunca pasan por GitHub Actions.

## Permisos
Directorio `700`, archivos `644`. Compose sin Swarm monta los secretos como bind mount y no permite cambiar su dueño o modo; con `600` los contenedores no root (postgres, node, svc) no podrían leerlos. La protección en el host la da el directorio.

## Rotación
- **JWKS:** genera una clave nueva con otro `kid`, publica ambas, firma con la nueva y retira la vieja tras más de 5 min (la vida del token). Actualiza también `jwt_public_key.pem` de `bio-svc` (admite varias claves: concatena los PEM durante el solapamiento).
- **`template_key`:** nunca se borra una clave en estado `SOLO_DESCIFRADO`.
