# Propuesta: huecos de especificación de la tabla del PR 2

- **Issue:** #36 (ola 0, prioridad 1: desbloquea el login)
- **ADR:** `docs/adr/ADR-0012-identidad-auth-svc-bff.md` (aceptado) y `docs/adr/ADR-0015-sub-bff-y-sin-limite-por-ip.md` (aceptado; `sub=bff` y descarte del límite por IP).
- **Decisiones que toca:** D1 (ninguna credencial ni `sesion_ref` en el navegador), D4 (logout coordinado), D5 (`sub` del token interno en la llamada de contraseña), D10 (consentimiento antes del reto de enrolamiento), D11 (bloqueos), D12/R10 (`revocada_en` lo escribe `auth-svc`).

## Problema

Al comparar las secciones 4, 5 y 7 de `arquitectura_diagramas_tesis.md` con los diagramas (PR #34) quedaron tres huecos que no se pueden cerrar editando documentación:

1. **Logout.** Ni el texto (sección 4) ni el diagrama 04b dicen quién registra `revocada_en`. El `bff` no puede escribir en `auth-db` (R10).
2. **Reto de enrolamiento.** BIO-001 solo emite retos en `PENDIENTE_ROSTRO` y BIO-012 exige sesión ACTIVA con `pwd` + `otp` para enrolar: no hay ruta ni escenario para pedir el reto con el que se enrola. Bloquea la fase 6B de `bio-svc`.
3. **Límite por IP en `/bff/auth/*`.** El STRIDE de P4 lo deja «pendiente (#36)». Caddy no lo configura y la imagen `caddy:2` no trae el módulo.

Además, `bff-auth.yaml` y `auth-bio.yaml` estaban «Por escribir», y #62, #64 y #69 los necesitan.

## Alcance

1. Logout: el `bff` borra `sess:*` y expira la cookie; luego pide a `auth-svc` que registre la revocación. Escenarios `SES-011` a `SES-014`.
2. Reto de enrolamiento con propósito (`LOGIN` / `ENROLAMIENTO`) y `POST /bff/auth/face/enroll/challenge`. Escenarios `BIO-019` a `BIO-023`.
3. Límite por IP: **descartado de forma explícita** (justificación en `design.md`). Para cubrir el hueco que deja, límite de TOTP por presesión y por cuenta: `AUT-011` y `AUT-012`.
4. `sub=bff` en el token interno solo para la llamada de contraseña (antes el contrato exigía un UUID de usuario que en ese paso no existe). Escenario `TOK-016`.
5. Contratos OpenAPI 3.1:
   - `contracts/openapi/bff-auth.yaml` (navegador ↔ `bff`)
   - `contracts/openapi/auth-svc.yaml` (`bff` → `auth-svc`; nuevo, lo da por hecho ADR-0012)
   - `contracts/openapi/auth-bio.yaml` (`auth-svc` → `bio-svc`)
   - Se ajustan `contracts/token-interno/contrato.md` (claims `sub` y `amr`) y `contracts/README.md`.
6. El estado `PENDIENTE_ENROLAMIENTO` queda **reservado**: aparece en los contratos y el reto de enrolamiento lo acepta (BIO-023), pero ninguna pieza lo produce hasta #82.

## Fuera de alcance

- Primer ingreso, bloqueo por contraseña (5 → 15 min), enrolamiento obligatorio y las rutas de condiciones/consentimiento: #82. Este cambio solo deja preparado `PENDIENTE_ENROLAMIENTO`.
- Pipeline facial (PAD, gesto, calidad, ArcFace): #83.
- Revocación masiva (cambio de contraseña, administrador, consentimiento): ya cubierta por AUT-010, SES-008 y BIO-018; el contrato solo admite `motivo = LOGOUT` por ahora.
- Cualquier código, y los cambios en `docs/arquitectura/` (diagramas): van como tareas.

## Escenarios

**Nuevos** (deltas en `specs/`):

| ID | Capacidad | Nivel | Resumen |
|---|---|---|---|
| AUT-011 | autenticacion | servicio | 5 TOTP fallidos en una presesión la eliminan |
| AUT-012 | autenticacion | servicio | 5 TOTP fallidos acumulados en la cuenta → bloqueo 15 min |
| SES-011 | sesion | aceptacion | Logout invalida la cookie de inmediato |
| SES-012 | sesion | servicio | El `bff` borra la sesión y `auth-svc` registra `revocada_en` |
| SES-013 | sesion | servicio | El logout no depende de `auth-svc` |
| SES-014 | sesion | servicio | Logout sin CSRF no cierra la sesión |
| BIO-019 | biometria | aceptacion | Reto de enrolamiento con sesión ACTIVA `pwd` + `otp` |
| BIO-020 | biometria | servicio | Sin `pwd` + `otp` no hay reto de enrolamiento |
| BIO-021 | biometria | servicio | Sin consentimiento vigente no hay reto de enrolamiento |
| BIO-022 | biometria | servicio | Un nonce no sirve para otro propósito |
| BIO-023 | biometria | servicio | Reto de enrolamiento aceptado en `PENDIENTE_ENROLAMIENTO` |
| TOK-016 | autorizacion-interna | servicio | `sub=bff` solo abre el endpoint de contraseña |

El logout va en `sesion` y no en `autenticacion`, como sugería el issue, porque amplía el requisito «Expiración y revocación en el servidor» y la transición ACTIVA → REVOCADA del diagrama 8.

**Existentes que cubre sin cambiarlos:** BIO-001, BIO-012 (los complementa BIO-019), AUT-007 (sigue siendo cierto; la ruta TOTP además se acepta desde `PENDIENTE_ROSTRO`), SES-009 (la parte de UI del logout).

Ningún ID existente cambia ni se reutiliza.
