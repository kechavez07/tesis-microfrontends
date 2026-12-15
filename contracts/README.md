# Contratos

Fuente de verdad entre piezas. Solo el subagente `arquitecto` (o el coordinador) los modifica, y cada cambio lleva un ADR en `docs/adr/`.

| Archivo | Contenido | Estado |
|---|---|---|
| `token-interno/contrato.md` | JWT interno ES256 por `aud`, regla del emisor por estado de sesión, intercambio y revocación para `admin-svc` (ADR-0020), JWKS, validación obligatoria | Definido (roles según ADR-0022) |
| `pact/bff-<svc>.json` | Pacts que genera el `bff` (consumidor) y verifica cada servicio (proveedor) | Se generan con las pruebas |
| `shell-api.md` | Interfaz shell ↔ MFE, eventos de sesión, sesión pendiente de enrolamiento, `window.__shell`, montaje, puente del historial, excepciones por ruta de `/sso` y `/admin` (ADR-0015) | Definido |
| `manifiesto.md` | Registro de módulos del shell, `manifest.json` de `/mf/<nombre>/` con SRI, publicación y carga (ADR-0015) | Definido (cambio `composicion-web-components`) |
| `openapi/bff-auth.yaml` | Navegador ↔ `bff`: `/bff/auth/password`, `/password/cambio`, `/totp`, `/totp/configuracion`, `/totp/configuracion/confirmacion`, `/face/challenge`, `/face/verify`, `/face/enroll/challenge`, `/face/enroll`, `/condiciones`, `/condiciones/aceptacion`, `/consentimiento/revocacion`, `/logout`, `/bff/session`; estados y lista blanca de `PENDIENTE_ENROLAMIENTO` | 0.3.0 (sin `BIBLIOTECARIO` en `Sesion.roles`, ADR-0022) |
| `openapi/auth-svc.yaml` | `bff` → `auth-svc`: factores, primer ingreso, enrolamiento, condiciones y consentimiento, revocación de sesión, perfil y aserción (ADR-0012) | 0.3.0 (τ como distancia, ADR-0021; `/admin/usuarios*` para `admin-svc` con `act`, ADR-0020) |
| `openapi/bff-interno.yaml` | `admin-svc` → `bff`: `/internal/token/intercambio` (token `aud=auth-svc` con `act`) y `/internal/sesiones/revocacion` (ADR-0020) | 0.1.0 (cambio `modulos-de-negocio`) |
| `openapi/auth-bio.yaml` | `auth-svc` → `bio-svc`: reto con propósito, verificación, enrolamiento, supresión (con token de supresión, ADR-0019) | 0.3.1 (`puntaje` es la distancia coseno, ADR-0021; controles de la captura e identificadores, ADR-0024) |
| `graphql/admin.graphql` | SDL del servicio GraphQL de administración (`/graphql/admin`): usuarios, alta con contraseña temporal, cambio de rol, desactivación | 1.0.0 (cambio `modulos-de-negocio`, ADR-0020) |
| `graphql/academico.graphql` | SDL del servicio GraphQL académico (`/graphql/academico`): materias, notas, estudiantes del semestre, asignación de semestre por el administrador | 1.0.0 (cambio `modulos-de-negocio`, ADR-0020) |
| `graphql/biblioteca.graphql` | SDL del servicio GraphQL de biblioteca (`/graphql/biblioteca`): búsqueda en el catálogo fijo y reservas propias | 1.0.0 (cambio `modulos-de-negocio`, ADR-0022) |
| `graphql/errores.json` | Catálogo cerrado de errores GraphQL de dominio: mensaje fijo por `extensions.code` y códigos admitidos por módulo; el `bff` normaliza contra él (ADR-0023) | 1.0.0 (cambio `errores-graphql-dominio`) |

Orden recomendado: `bff-auth.yaml` y `auth-bio.yaml` primero (desbloquean el login), luego los SDL.

## Convenciones de los SDL de dominio (`graphql/*.graphql`)

- **Lista cerrada (R6).** El `bff` valida cada operación contra el SDL de su módulo antes de emitir el token y reenviarla (TOK-013). Un campo, argumento o tipo que no esté en el archivo no existe. Cada servicio sirve exactamente el mismo esquema.
- **Sin federación ni introspección en producción (R15).** Sin `@key`, `@shareable` ni `_entities`; el `bff` y el servicio rechazan `__schema` y `__type` en producción (TOK-014).
- **Identidad solo por el token interno (R4, R10).** Ninguna operación recibe el identificador de quien llama: se toma de `sub`. Los identificadores de usuario que aparecen como argumento (`usuarioId`, `estudianteId`) son el UUID lógico de `usuario.id` de `auth-svc`.
- **Autorización por rol y propiedad, con fallo cerrado.** Cada campo de `Query` y `Mutation` indica en su descripción los roles que lo pueden usar y sus escenarios.
- **Errores genéricos (R14).** Un error se expresa con `extensions.code` y un mensaje fijo por código, sin trazas, SQL ni sugerencias de campos. Códigos comunes: `FORBIDDEN` (rol insuficiente o recurso ajeno; idéntico si el recurso no existe), `BAD_USER_INPUT` (validación), `INTERNAL_SERVER_ERROR`. Códigos de negocio propios: `SIN_EJEMPLARES` y `LIMITE_RESERVAS` (biblioteca), `EMAIL_EN_USO` y `NOT_FOUND` (administración, solo para `ADMIN`). Los mensajes y los códigos de cada módulo están en `graphql/errores.json`; el `bff` sustituye cualquier otro código por `INTERNAL_SERVER_ERROR` (ADR-0023).
- **Límites.** Toda lista que puede crecer tiene `limite` acotado y, si hace falta, `desplazamiento`. Los límites de profundidad y complejidad del `bff` y del servicio se aplican además de estos argumentos.
- **Versionado.** Una versión semántica por SDL en esta tabla. Quitar o renombrar un campo, argumento o valor de enum es un cambio mayor y lleva cambio SDD; añadir un campo opcional es menor.
