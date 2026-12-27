# Pruebas de carga (k6)

Mediciones del OE4 (issue #107). Solo contra el entorno local de evaluación (`make up-eval`, #106):
los scripts rechazan cualquier `BASE_URL` que no sea `https://localhost` o `https://127.0.0.1`.

| Script | Qué hace |
|---|---|
| `navegacion.js` | Inicia una sesión por usuario de prueba y los usuarios virtuales navegan por los módulos de su rol con esas sesiones. |
| `login.js` | Login completo (contraseña + TOTP o rostro), una consulta por módulo y logout. Pocas iteraciones. |

## Usuarios de prueba

`USERS_FILE` es la ruta absoluta de un JSON **fuera del repo** con la forma de `usuarios.ejemplo.json`.
Ese archivo y todos los que cita deben tener rutas absolutas fuera del repo; si no, el script no arranca.
No contiene secretos, solo rutas a ellos.

- `passwordFile`: contraseña. `totpSecretFile`: secreto TOTP en base32. Los genera #106.
- `rol`: `ESTUDIANTE`, `DOCENTE` o `ADMIN`. `navegacion.js` exige que entre todos cubran los tres
  módulos, así que hace falta un `ADMIN`.
- Cada usuario debe estar **enrolado y con consentimiento vigente**, también si solo usa TOTP: si no,
  la sesión queda en `PENDIENTE_ENROLAMIENTO` y no llega a ningún módulo (AUT-023, SES-015).
- `rostro` (solo `FACTOR=face`): fotogramas JPEG que aporta la persona, por gesto. El script los
  envía en el orden que pide el reto; entre dos gestos no pueden sumar más de 15. Nunca van a git (R8).

## Uso

Desde esta carpeta:

```bash
export USERS_FILE=/ruta/fuera/del/repo/usuarios.json

k6 run -e VUS=10 -e DURATION=2m navegacion.js     # repetir por nivel: 1 … 1000
k6 run -e VUS=3 -e ITERATIONS=5 login.js          # TOTP
k6 run -e FACTOR=face -e ITERATIONS=5 login.js    # pipeline facial
```

| Variable | Por defecto | Uso |
|---|---|---|
| `BASE_URL` | `https://localhost` | Debe coincidir con `APP_ORIGIN` del `bff`. |
| `FACTOR` | `totp` | `totp` o `face`. En `navegacion.js` conviene `totp`. |
| `VUS` | 1 | En `login.js`, como máximo un usuario virtual por usuario de prueba. |
| `DURATION`, `THINK_S` | `1m`, 1 | Solo `navegacion.js`: duración y pausa entre recorridos. |
| `ITERATIONS` | 3 | Solo `login.js`: logins por usuario virtual. |
| `OUT_DIR` | `../../docs/evidencias/rendimiento` | Debe existir. |

No uses `--http-debug` ni `--out` con cuerpos: mostrarían contraseñas, códigos y cookies (R11).

## Métricas

Los resultados se guardan en un JSON nuevo por ejecución (no se sobrescribe), con `p50`, `p95`,
`n`, `media`, `min` y `max` en milisegundos.

| Métrica | Definición |
|---|---|
| `respuesta_<módulo>` | Tiempo de respuesta completo de la consulta GraphQL del módulo. |
| `latencia_<módulo>` | Tiempo hasta el primer byte de esa consulta. |
| `respuesta_pagina` | Documento del módulo y su `manifest.json`. Los bundles con hash no se miden: el navegador los cachea. |
| `login_exito` | Proporción de logins que terminan en una sesión `ACTIVA`. |
| `login_duracion` | Suma de los tiempos de las peticiones de un login correcto. No incluye la espera del paso TOTP. |
| `sesion_propagada` | Proporción de consultas a módulos que la misma cookie resuelve sin volver a iniciar sesión (200 sin `errors`). |
| `pipeline_facial` | Tiempo de respuesta de `POST /bff/auth/face/verify` (`bff` + `auth-svc` + `bio-svc`). |

## Límites

- Un código TOTP no se reutiliza (AUT-008): cada usuario hace como mucho un login por paso de 30 s.
  No ejecutes los dos scripts a la vez con los mismos usuarios.
- `login.js` se detiene tras 3 fallos seguidos, antes de bloquear la cuenta. Con `FACTOR=face` los
  fallos se acumulan entre ejecuciones: a los 50 la cuenta queda solo con TOTP (R9).
- No hay umbrales de aprobado: los scripts miden, no juzgan.

## Pruebas de las funciones puras

```bash
node --test tests/load/pruebas/*.test.mjs   # desde la raíz del repo
```
