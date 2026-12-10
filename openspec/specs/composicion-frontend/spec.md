# composicion-frontend — Especificación

## Propósito
Composición de cuatro microfrontends heterogéneos (React, Next.js, Angular) bajo un shell en el mismo origen, con carga por rol y un único contrato de llamada. Fuente: diagrama 2, decisiones D2–D4, `contracts/shell-api.md`.

## Requisitos

### Requisito: Mismo origen por rutas
El sistema DEBE servir shell, MFE, `/bff/*` y `/graphql/*` desde un único origen.

#### Scenario: [FE-001] Todas las rutas comparten origen
- **Nivel**: aceptacion
- **WHEN** se navega a `/`, `/sso`, `/admin`, `/academico` y `/biblioteca`
- **THEN** todas las peticiones de datos van al mismo origen y no hay respuestas con `Access-Control-Allow-Credentials`

### Requisito: Carga de remotos por rol
El shell DEBE cargar solo los MFE que permiten los roles de la sesión.

#### Scenario: [FE-002] Un estudiante no carga el MFE de administración
- **Nivel**: aceptacion
- **GIVEN** una sesión con rol ESTUDIANTE
- **WHEN** navega a `/admin`
- **THEN** el shell no descarga el remoto de `mf-admin` y muestra "sin acceso"

#### Scenario: [FE-003] Cada rol ve su menú
- **Nivel**: aceptacion
- **WHEN** inician sesión un ESTUDIANTE, un DOCENTE, un BIBLIOTECARIO y un ADMIN
- **THEN** cada uno ve solo las secciones de su rol

### Requisito: Contrato de llamada único
Cada MFE DEBE hacer sus llamadas mediante el contrato del shell, con `credentials: 'include'` y `X-CSRF-Token`.

#### Scenario: [FE-004] Los cuatro MFE envían cabecera CSRF y cookie
- **Nivel**: aceptacion
- **WHEN** cada MFE ejecuta una operación de datos
- **THEN** la petición lleva `X-CSRF-Token` y la cookie, y ninguna lleva `Authorization`

#### Scenario: [FE-005] Ningún MFE llama a un backend directamente
- **Nivel**: aceptacion
- **WHEN** se registran todas las peticiones de red durante un recorrido completo
- **THEN** solo hay peticiones a activos estáticos, `/bff/*` y `/graphql/*`

### Requisito: Cámara solo en el MFE de SSO
El sistema DEBE limitar el uso de la cámara al propio origen y al flujo de `mf-sso`.

#### Scenario: [FE-006] Política de permisos de cámara
- **Nivel**: aceptacion
- **THEN** las respuestas HTML incluyen `Permissions-Policy: camera=(self)`

#### Scenario: [FE-007] MediaPipe se sirve localmente con integridad
- **Nivel**: aceptacion
- **WHEN** `mf-sso` carga MediaPipe
- **THEN** el WASM y los modelos se sirven desde el mismo origen con versión fijada y sin peticiones a CDN

### Requisito: El shell no monta módulos con la sesión pendiente de enrolamiento
Si `GET /bff/session` responde `estado = PENDIENTE_ENROLAMIENTO`, el shell NO DEBE montar ningún MFE de dominio ni llamar a `/graphql/*`, y DEBE llevar al usuario a `/sso` para completar las condiciones y el registro del rostro. Un 403 de `/graphql/*` NO DEBE tratarse como fin de sesión.

#### Scenario: [FE-008] El shell lleva a /sso una sesión pendiente de enrolamiento
- **Nivel**: aceptacion
- **GIVEN** un navegador con una sesión en `PENDIENTE_ENROLAMIENTO`
- **WHEN** abre `/`, `/academico` o `/biblioteca`
- **THEN** termina en `/sso` mostrando el paso de condiciones o de registro del rostro
- **AND** durante el recorrido no se pide ningún `manifest.json` ni script de `/mf/academico/` o `/mf/biblioteca/` ni ningún documento de `/admin` (ADR-0015), y no hay ninguna petición a `/graphql/*`
- **AND** no se publica `session:ended` en `BroadcastChannel('auth')` y la cookie sigue siendo válida (`GET /bff/session` responde 200)
