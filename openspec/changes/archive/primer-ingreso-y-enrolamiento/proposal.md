# Propuesta: primer ingreso, bloqueo por contraseña y enrolamiento obligatorio

- **Issue:** #82 (ola 0). Depende de #36 (cambio `huecos-spec-tabla-pr2`), #80 y #81.
- **ADR:** `docs/adr/ADR-0016-enrolamiento-facial-obligatorio.md` (aceptado) y `docs/adr/ADR-0019-token-de-supresion-auth-svc-bio-svc.md` (nuevo en este cambio: token de supresión para reintentar el borrado de la plantilla). Este cambio fija lo que ADR-0016 deja a #82: las rutas exactas de `PENDIENTE_ENROLAMIENTO`, la respuesta del resto (`/graphql/*` → 403), el valor del enum `sesion.estado` y los escenarios.
- **Decisión de diseño del issue:** opción A, aprobada por la persona responsable el 5-dic (comentario en #82).
- **Decisiones que toca:** D1/R1 (cookies), D5/R4 (tokens internos solo en `ACTIVA` para los servicios de dominio; token de supresión de `auth-svc`, ADR-0019), D9/R7 (segundo factor decidido en el servidor), D10/R8 (consentimiento y supresión), D11/R9 (bloqueos), R12 (secreto del primer administrador), R14 (errores genéricos).

## Problema

1. **Bloqueo por contraseña.** `alcance-funcional.md` (sección 1, «Bloqueos») fija 5 fallos de contraseña → 15 min, pero no hay escenario. #36 dejó a #82 el instrumento del bloqueo de cuenta que comparte con el TOTP ([AUT-012]).
2. **Primer ingreso.** El usuario recibe una contraseña temporal (`debe_cambiar = true`), pero no hay rutas ni escenarios para cambiarla, configurar TOTP, aceptar las condiciones y registrar el rostro.
3. **Enrolamiento obligatorio (ADR-0016).** `PENDIENTE_ENROLAMIENTO` está reservado desde #36, pero ninguna pieza lo produce ni dice qué permite. [BIO-012] y [BIO-013] contradicen ADR-0016, y [BIO-018] dice que tras revocar «el factor pasa a TOTP» para siempre.
4. **Primer administrador.** `alcance-funcional.md` («Datos de semillas») pide crearlo por comando de `auth-svc` con la contraseña de un Docker secret.

## Alcance (opción A)

1. Cambio de contraseña temporal y configuración de TOTP con `__Host-presid`, en ese orden y sin saltar pasos ([AUT-015]–[AUT-020], [AUT-022]).
2. Al confirmar el primer código TOTP, la sesión pasa a `__Host-sid` en `PENDIENTE_ENROLAMIENTO` con `amr = ["pwd","otp"]` ([AUT-021]). Lo mismo tras el TOTP de un usuario sin rostro registrado, por ejemplo tras revocar ([AUT-023]).
3. En `PENDIENTE_ENROLAMIENTO` solo se permiten las condiciones, el enrolamiento, `GET /bff/session` y el logout. `/graphql/*` responde **403**, no 401, para no disparar `session:ended` ([SES-015], [FE-008]). Dura 15 min como máximo ([SES-017]).
4. Dos capas de defensa: lista blanca con fallo cerrado en el `bff` ([SES-016]) y emisor de tokens que no firma para `admin-svc`, `academico-svc` ni `biblioteca-svc` fuera de `ACTIVA` ([TOK-017]).
5. Solo registrar el rostro pasa la sesión a `ACTIVA`, con identificador regenerado ([SES-018], [SES-019]).
6. Aceptación de las condiciones versionadas ([BIO-024]) y revocación en «Mi cuenta» con supresión física y cierre de todas las sesiones ([BIO-025]). Si `bio-svc` falla, el consentimiento queda revocado en el acto, `auth-svc` deja de usar la plantilla y reintenta la supresión sin intervención del usuario hasta completarla ([BIO-026]–[BIO-028]; corrección aprobada el 5-dic en #82). Todo borrado se limita a las plantillas anteriores a la revocación ([BIO-029]).
7. Bloqueo por contraseña de 15 min, uniforme con [AUT-004] ([AUT-013], [AUT-014]).
8. Comando `crear_admin` de `auth-svc` con la contraseña desde un Docker secret ([AUT-024], [AUT-025]). El secreto `admin_password_inicial` lo crea #86 (`infra`), no este cambio.
9. Deltas aditivos de contrato: `bff-auth.yaml`, `auth-svc.yaml` y `auth-bio.yaml` 0.2.0, `token-interno/contrato.md`, `shell-api.md` y `README.md`.
10. Token de supresión firmado por `auth-svc` con clave propia, válido solo en `DELETE /plantillas/{usuario_ref}` de `bio-svc`, para el reintento sin usuario (ADR-0019, [TOK-018]).

**Interpretación del criterio del issue.** «La cookie `__Host-sid` solo tras completar el flujo» se lee como «`__Host-sid` **con acceso a datos** solo tras completar el flujo» (opción A). Los contratos de #36 y #110 solo reciben añadidos: rutas, valores de enumeración, cabeceras, un esquema de seguridad alternativo en `DELETE /plantillas/{usuario_ref}`, y descripciones que decían «reservado para #82». La única regla que cambia es «emisor único: `bff`» de `token-interno/contrato.md`, que gana la excepción del token de supresión; por eso lleva ADR-0019.

## Fuera de alcance

- Escenarios de Académico, Biblioteca y Administración; el pipeline facial (PAD, gesto, calidad, ArcFace; ADR-0017); cualquier código.
- **Límite de 3 intentos de enrolamiento por sesión** (diagrama 7, paso 6): va con el pipeline facial (#83). Mientras tanto, el TTL de 15 min de `PENDIENTE_ENROLAMIENTO` acota los intentos.
- **Reenrolamiento tras 50 fallos ([BIO-010])**: lo gestiona Administración (diagrama 7, «Reenrolamiento tras 50 fallos»). `biometria_deshabilitada` no lleva a `PENDIENTE_ENROLAMIENTO`.
- **Volver a aceptar las condiciones cuando cambie su versión**: el consentimiento vigente es el último no revocado; exigir la versión nueva a quien aceptó una anterior queda como trabajo futuro.
- Reinicio de contraseña por el administrador (`mf-admin`).
- La actualización de los diagramas 3, 5, 6, 7 y 8 va como tarea (tarea 12 de `tasks.md`).

## Escenarios

**Nuevos** (deltas en `specs/`):

| ID | Capacidad | Nivel | Resumen |
|---|---|---|---|
| AUT-013 | autenticacion | servicio | 5 contraseñas fallidas → cuenta bloqueada 15 min, respuesta uniforme |
| AUT-014 | autenticacion | aceptacion | El bloqueo no revela si la cuenta existe |
| AUT-015 | autenticacion | aceptacion | Contraseña temporal → `CAMBIO_PASSWORD` con presesión |
| AUT-016 | autenticacion | servicio | Cambiar la contraseña temporal → `CONFIGURAR_TOTP` |
| AUT-017 | autenticacion | servicio | Contraseña nueva fuera de la política → 400 |
| AUT-018 | autenticacion | servicio | Contraseña actual incorrecta en el cambio cuenta como fallo |
| AUT-019 | autenticacion | servicio | Una presesión de primer ingreso no se salta pasos |
| AUT-020 | autenticacion | servicio | Configurar TOTP entrega un secreto provisional |
| AUT-021 | autenticacion | aceptacion | Confirmar el primer TOTP → `__Host-sid` en `PENDIENTE_ENROLAMIENTO` |
| AUT-022 | autenticacion | servicio | Código de confirmación incorrecto no activa TOTP |
| AUT-023 | autenticacion | servicio | Sin rostro registrado, el TOTP lleva a `PENDIENTE_ENROLAMIENTO` |
| AUT-024 | autenticacion | servicio | `crear_admin` crea el primer administrador desde el secreto |
| AUT-025 | autenticacion | servicio | Sin el secreto, `crear_admin` falla sin crear nada |
| SES-015 | sesion | aceptacion | `/graphql/*` responde 403 en `PENDIENTE_ENROLAMIENTO` |
| SES-016 | sesion | servicio | Lista blanca con fallo cerrado |
| SES-017 | sesion | servicio | `PENDIENTE_ENROLAMIENTO` caduca a los 15 min aunque haya actividad |
| SES-018 | sesion | servicio | Registrar el rostro pasa la sesión a `ACTIVA` |
| SES-019 | sesion | servicio | Un enrolamiento fallido no activa la sesión |
| TOK-017 | autorizacion-interna | servicio | El emisor no firma tokens de dominio fuera de `ACTIVA` |
| TOK-018 | autorizacion-interna | servicio | El token de supresión solo borra la plantilla de su sujeto, una vez |
| BIO-024 | biometria | servicio | Aceptar las condiciones registra el consentimiento |
| BIO-025 | biometria | servicio | La revocación suprime la plantilla y cierra todas las sesiones |
| BIO-026 | biometria | servicio | Si `bio-svc` no confirma la supresión, la revocación se completa y la supresión queda pendiente |
| BIO-027 | biometria | servicio | La supresión pendiente se reintenta sin intervención del usuario |
| BIO-028 | biometria | servicio | Con el consentimiento revocado no hay login facial aunque la plantilla exista |
| BIO-029 | biometria | servicio | Un borrado que llega tarde no suprime la plantilla nueva |
| FE-008 | composicion-frontend | aceptacion | El shell lleva a `/sso` una sesión pendiente de enrolamiento |

**Modificados** (ADR-0016): [BIO-012] (también en `PENDIENTE_ENROLAMIENTO`), [BIO-013] (sin opción de continuar con TOTP), [BIO-018] (el siguiente ingreso exige registrarse).

**Existentes que siguen igual:** [AUT-003], [AUT-007] (su THEN sigue siendo cierto; con un usuario sin rostro la sesión queda en `PENDIENTE_ENROLAMIENTO`, [AUT-023]), [AUT-009], [AUT-011], [AUT-012], [BIO-019] (reenrolar desde `ACTIVA`), [BIO-023].

Ningún ID existente se reutiliza.
