# Aceptación de los hitos 1 y 2 (issue #72)

## Actualización del 2026-12-24 (comparador de prueba, #346; cierra el recorrido de #180)

`develop` en `029a187`, stack aislado (compose base + `docker-compose.ci.yml`, `BIO_UMBRAL_TAU=0.5`), base de datos nueva en cada ejecución. Dos ejecuciones completas: **50 pasan, 9 en `fixme`, 0 fallan** en las dos. Este bloque sustituye el estado de las secciones siguientes, que quedan como historial.

- Recorrido de #180 en verde: primer ingreso completo por las pantallas de `mf-sso` (cambio de contraseña, TOTP, condiciones y rostro sintético) hasta `ACTIVA` (`primer-ingreso.spec.ts`).
- La cámara se sustituye por un lienzo de color plano y los fotogramas de API son JPEG planos: nunca un rostro (R8). El comparador de `runtime-ci` solo compara píxeles, así que estas pruebas no dicen nada sobre la biometría real.
- Playwright usa `workers: 1`. Los módulos corren en un proyecto posterior (`modulos`) y ADM-006 en el último (`adm-006`). Si falla el primer proyecto, los otros dos no se ejecutan.
- BIO-012 pasa a `biometria.spec.ts` con una cuenta propia. Exige lo que dice el contrato: 201 al enrolar, 409 `reto_invalido` al repetir el nonce y 403 para una sesión `pwd` + `face`.
- Las pruebas que cambian una cuenta (logout, revocación, rol) crean la suya por la API de administración, con correo `zz.*`.
- Cubren código ya fusionado: nacieron sin fase RED.

### Partes internas no observables desde el navegador

Cada prueba comprueba lo observable; lo interno queda cubierto por una prueba de nivel inferior, revisada el 2026-12-24.

| Escenario | Parte interna | Cubierta por |
|---|---|---|
| AUT-007 | `amr = ["pwd","otp"]` | Observable indirecto: el reto de enrolamiento responde 201 |
| AUT-021 | `sid_hash` en `user_sessions:{U}` | `services/bff/tests/integration/session.spec.ts` |
| BIO-001 | `bio-db` guarda solo `nonce_hash` | `services/bio-svc/tests/integration/test_challenges.py` |
| BIO-004 | `amr = ["pwd","face"]` (se observa que falta `otp`: 403) | `services/auth-svc/tests/integration/test_face_db.py` |
| BIO-012 | «No se crea plantilla» en los rechazos | `services/auth-svc/tests/unit/test_face.py`, `test_consent.py` |
| BIO-018 | Borrado físico de la plantilla y auditoría | `services/bio-svc/tests/integration/test_templates.py`, `services/auth-svc/tests/integration/test_first_access_db.py` |
| SES-008 | `sesion.motivo_revocacion` | `services/auth-svc/tests/integration/test_admin_users_db.py` |

SES-008 revoca con `cambiarRol`: no existe una operación de administración que solo cierre sesiones.

### En `fixme`

| Escenarios | Motivo | Quién |
|---|---|---|
| BIB-001, BIB-003, BIB-006, BIB-007, TOK-008 | El `bff` llama a `POST /graphql` y `biblioteca-svc` solo sirve `/graphql/biblioteca`: 404, el navegador recibe 502 | `php-biblioteca`, en curso |
| PLT-009 | `/docs` y `/openapi.json` responden 200 con el `index.html` del shell; la introspección sí se rechaza | `infra`, después de #345 |
| BIO-019 | Ninguna prueba de integración lee la fila `reto_liveness` de un reto `ENROLAMIENTO` (`proposito`, usuario y `sesion_ref`) | `biometria` |
| AUT-010 | El contrato solo permite cambiar una contraseña temporal | `arquitecto` |
| FE-022 | Ningún módulo abre un diálogo | `arquitecto` |

PLT-009 y TOK-008 se ejecutaron sin `.fixme` y fallan por ese motivo. `trazabilidad.py` muestra como CUBIERTO un escenario en `fixme` que tiene pruebas de nivel inferior.

### Reproducir

Desde un stack con base nueva, con las semillas y `crear_admin --email admin@universidad.test`:

```bash
cd tests/acceptance && npm ci
BASE_URL=https://localhost SEMILLAS_PASSWORD_INICIAL_FILE=… ADMIN_PASSWORD_INICIAL_FILE=… npx playwright test
```

Si el borde no publica los puertos 443 y 80, define también `HTTP_BASE_URL` (PLT-002).

## Actualización del 2026-12-21 tras #71 (issue #90)

`develop` en `82ec562`, con la captura facial de `mf-sso` ya fusionada (#307), stack aislado y base de datos nueva: **16 pasan, 42 siguen en `fixme`, 0 fallan**.

- BIO-013 comprueba ahora que al pulsar «Aceptar» sí se pide la cámara. Así el «no la solicita» anterior puede fallar; queda sin efecto el límite anotado abajo para BIO-013.
- FE-007 ya no está bloqueada por falta de MediaPipe en `mf-sso`. Sigue en `fixme`: es de composición y queda fuera de #90.
- BIO-018 y BIO-019 siguen bloqueadas por la causa 1.

## Actualización del 2026-12-21 (issue #90)

Con `auth-svc` ya sirviendo `/face/*` (#301), sobre un stack aislado y base de datos nueva: **16 pasan, 42 siguen en `fixme`, 0 fallan**. El texto que sigue describe la ejecución de #72; la causa 2 ya no aplica.

- Antes del cambio: 14 pasan y falla AUT-007 con 403 en el reto de enrolamiento, porque la cuenta no había aceptado las condiciones (BIO-021). El job `aceptacion` del CI solo corre en `develop → main`, así que nadie lo había visto.
- AUT-007 ahora exige 201 (antes 201 o 502).
- BIO-012 queda activa en `primer-ingreso.spec.ts`. Nació en verde. Que la petición llega a `bio-svc` se observa porque el mismo nonce repetido responde 409. No se observan desde el navegador el 403 de una sesión sin `otp` (requiere login facial; lo cubre `test_consent.py`) ni que `bio-db` quede sin plantilla.
- BIO-018 y BIO-019 siguen bloqueadas por la causa 1.

Ejecución del 2026-12-21 contra el compose base más `docker-compose.ci.yml`, en un proyecto aislado y con base de datos nueva: **15 pasan, 43 siguen en `fixme`, 0 fallan**.

## Activas

| Escenarios | Archivo |
|---|---|
| AUT-002, AUT-004, AUT-014, AUT-015 (ya estaban) | `autenticacion.spec.ts` |
| AUT-007, AUT-021, SES-001, SES-015, FE-008, BIO-013 | `primer-ingreso.spec.ts` |
| FE-006, FE-012 | `composicion-frontend.spec.ts` |
| PLT-002, PLT-005, PLT-008 | `plataforma.spec.ts` |

Las pruebas nuevas cubren código ya fusionado: nacieron en verde, sin fase RED.

`primer-ingreso.spec.ts` hace un único primer ingreso con la cuenta `docente.segundo` y sus pruebas van en serie. Igual que AUT-014, necesita una base de datos nueva en cada ejecución.

Límites de lo comprobado:

- AUT-007: `amr` no llega al navegador; al pedir el reto de enrolamiento el `bff` no responde 403, sino 502 (causa 2) o, cuando exista la ruta, 201. La sesión resultante es `PENDIENTE_ENROLAMIENTO`, no `ACTIVA`.
- AUT-021: la pertenencia de `sid_hash` a `user_sessions:{U}` es estado de Redis; no se observa desde el navegador.
- BIO-013: `mf-sso` todavía no tiene código de cámara, así que la parte «no solicita la cámara» no puede fallar hoy.

## Bloqueadas

Dos causas de fondo, verificadas en `develop`:

1. **Ningún usuario puede llegar a `ACTIVA` por la API pública.** `auth-svc` exige rostro enrolado y consentimiento; `bio-svc` arranca sin modelos (`_NoModels`) y `services/bio-svc/tests/fakes/` no tiene comparador de prueba, aunque `runtime-ci` lo espera.
2. **`auth-svc` no implementa las rutas `/face/*`** del contrato: el `bff` recibe 404 y responde 502.

| Escenarios | Falta |
|---|---|
| AUT-001, BIO-001, BIO-004 | Usuario con rostro enrolado (causas 1 y 2) |
| BIO-012 | Que la petición llegue a `bio-svc` (causa 2) |
| SES-002, SES-004, SES-008, SES-009, SES-010, SES-011 | Sesión `ACTIVA` (causa 1) |
| BIO-008, BIO-018, BIO-019, AUT-010 | Sesión `ACTIVA` (causa 1); BIO-019 además la causa 2 |
| FE-001, FE-002, FE-003, FE-004, FE-005, FE-009, FE-013, FE-014, FE-016, FE-018, FE-019, FE-020, FE-022, FE-023 | Sesión `ACTIVA` (causa 1) |
| FE-007 | MediaPipe no está integrado en `mf-sso` |
| PLT-009 | La introspección solo se observa con sesión `ACTIVA` (causa 1) |
| ACA-001, ACA-002, ACA-003, ACA-005, ADM-001, ADM-003, ADM-006, BIB-001, BIB-003, BIB-006, BIB-007, TOK-008, TOK-010 | Sesión `ACTIVA` (causa 1); no son de los hitos 1 y 2 |

`trazabilidad.py` puede mostrar como CUBIERTO un escenario de esta tabla si tiene pruebas de nivel inferior: su aceptación sigue pendiente.
