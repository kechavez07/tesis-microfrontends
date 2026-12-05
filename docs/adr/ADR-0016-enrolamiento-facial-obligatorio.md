# ADR-0016: Enrolamiento facial obligatorio con aceptación de condiciones

- **Estado:** aceptado
- **Fecha:** 2026-12-05
- **Decisiones afectadas:** D10/R8 (consentimiento explícito y revocable) y la alternativa no biométrica TOTP de D9. D11 (bloqueos) no cambia.
- **Diagramas afectados:** 7 (registro / enrolamiento biométrico: paso 3 y fila «Revocación del consentimiento») y 8 (ciclo de vida de la sesión: estado `PENDIENTE_ENROLAMIENTO` y sus transiciones).
- **Modifica:** D9 y D10. No reemplaza ningún ADR.

## Contexto

D10 trata el consentimiento biométrico como explícito y revocable, y D9 ofrece TOTP como alternativa no biométrica. Tal como están, un usuario puede no aceptar el consentimiento y usar siempre contraseña + TOTP: el diagrama 7, paso 3, dice «¿acepta? **No** → fin; el usuario usa contraseña + TOTP», y BIO-013 exige que `mf-sso` «ofrece continuar con TOTP».

El 3-dic se decidió que, en el caso de estudio, el enrolamiento facial es obligatorio (`docs/arquitectura/alcance-funcional.md`, «Enrolamiento obligatorio»). Los usuarios son participantes voluntarios que firman un consentimiento informado de investigación, y la tesis necesita que todos usen el factor facial para medirlo. Con D9 y D10 tal como están, la decisión no se puede cumplir sin un ADR.

## Decisión

En el primer ingreso, y en el siguiente ingreso tras revocar el consentimiento, el usuario debe **aceptar las condiciones** (el consentimiento biométrico versionado de D10) y **registrar su rostro**. Sin aceptar no se continúa: la sesión no pasa a `ACTIVA` y solo puede aceptar las condiciones, enrolarse, consultar su sesión o cerrarla. TOTP **sigue siendo el respaldo ante fallos** del factor facial, pero **ya no sirve para evitar el registro**.

Se mantiene:

- **Consentimiento explícito, versionado y auditable** (D10/R8): se registra en `consentimiento_biometrico` con versión, IP y hash de evidencia antes de cualquier captura (BIO-013, BIO-021). Lo que cambia es que negarse impide continuar, no que se omita el consentimiento.
- **Revocación en «Mi cuenta»** (D10): borra físicamente la plantilla y queda auditoría (BIO-018). En el siguiente ingreso se vuelve a exigir aceptar las condiciones y registrarse.
- **TOTP como respaldo ante fallos** (D9, D11): se configura en el primer ingreso antes de aceptar las condiciones; tras 5 fallos faciales consecutivos se espera 30 s o se elige TOTP; tras 50 fallos acumulados, solo TOTP y nuevo registro.
- **Solo embeddings cifrados** (D10/R8): esta decisión no toca el tratamiento de la plantilla.

## Alternativas consideradas

| Alternativa | Por qué no |
|---|---|
| Mantener el enrolamiento opcional (D9 y D10 sin cambios) | Los participantes que no se registren no aportan datos del factor facial, que es lo que mide la tesis. La decisión del 3-dic lo descarta. |
| Enrolamiento obligatorio sin pantalla de condiciones | Incumple el consentimiento explícito de D10/R8 y de la LOPDP: el tratamiento de datos biométricos exige un consentimiento expreso y registrado, no implícito en el uso. |
| Aplazar el registro unos ingresos con TOTP y obligarlo después | Añade un contador y un estado intermedio para terminar en lo mismo, y durante ese plazo TOTP vuelve a servir para evitar el registro. |
| Cuentas «solo TOTP» que el administrador marca como excepción | Añade un flujo y un permiso nuevos en `mf-admin` sin uso en el caso de estudio: quien no quiere registrarse no participa en el estudio. Queda como trabajo futuro para un despliegue real. |

## Consecuencias

**Limitación para la tesis (va a Limitaciones).** La LOPDP exige que el consentimiento para tratar datos biométricos sea libre. Poner el registro facial como condición de acceso solo se justifica porque es un caso de estudio con participantes voluntarios que firman un consentimiento informado de investigación y pueden retirarse del estudio. En un despliegue universitario real habría que volver a la alternativa TOTP de D9 sin registro facial, y el sistema la conserva para ese caso porque TOTP sigue configurándose para todos.

**Escenarios que cambian (los escribe #82 en `openspec/changes/primer-ingreso-y-enrolamiento/`):**

- **BIO-013 (modificado).** Sin consentimiento vigente, `mf-sso` no solicita la cámara y **ya no ofrece continuar con TOTP**: el usuario solo puede aceptar las condiciones o cerrar sesión, y la sesión no pasa a `ACTIVA`.
- **BIO-018 (modificado).** Revocar elimina la plantilla y queda auditoría, pero «el factor pasa a TOTP» deja de ser permanente: en el siguiente ingreso se exige aceptar las condiciones y registrarse. TOTP **sigue siendo el respaldo ante fallos** (50 fallos acumulados → solo TOTP + nuevo registro, D11); lo que cambia es que ya no sirve para evitar el registro.
- **AUT-003 (se mantiene).** Sin plantilla activa, el segundo factor del login sigue siendo TOTP; lo nuevo es lo que viene después: con TOTP válido y sin plantilla, la sesión queda en `PENDIENTE_ENROLAMIENTO`, no en `ACTIVA` (escenarios nuevos de #82).
- **BIO-012 y BIO-019.** Hoy exigen sesión `ACTIVA` con `amr` `pwd` + `otp`; #82 decide si se reescriben o si basta con BIO-023, que ya acepta `PENDIENTE_ENROLAMIENTO`.

**Contratos.** `contracts/openapi/bff-auth.yaml` ya tiene `estado: ACTIVA | PENDIENTE_ENROLAMIENTO` y `auth-svc.yaml` devuelve `enrolamiento_requerido` en `GET /perfil` (#36). Las rutas exactas que permite `PENDIENTE_ENROLAMIENTO`, la respuesta del resto (`/graphql/*`) y el valor en el enum `sesion.estado` de `auth-db` los fija #82.

**Diagramas.** En el 7, el paso 3 pasa de «No → fin; el usuario usa contraseña + TOTP» a «No → no se continúa; solo cerrar sesión», y la fila de revocación pasa de «el factor pasa a TOTP» a «el siguiente ingreso exige un nuevo registro». En el 8 se añade `PENDIENTE_ENROLAMIENTO` (`__Host-sid`, rutas restringidas) con sus transiciones. Los actualiza #82 junto con los escenarios.

**Texto de D10.** El texto de D10 en `docs/arquitectura/arquitectura_diagramas_tesis.md` no cambia de sentido (el consentimiento sigue siendo explícito y revocable); el PR de este ADR propone añadir «En el caso de estudio, aceptarlo y registrarse es condición de acceso (ADR-0016)» y lo aplica el coordinador. R8 no cambia.
