# Contratos

Fuente de verdad entre piezas. Solo el subagente `arquitecto` (o el coordinador) los modifica, y cada cambio lleva un ADR en `docs/adr/`.

| Archivo | Contenido | Estado |
|---|---|---|
| `token-interno/contrato.md` | JWT interno ES256 por `aud`, JWKS, validación obligatoria | Definido |
| `pact/bff-<svc>.json` | Pacts que genera el `bff` (consumidor) y verifica cada servicio (proveedor) | Se generan con las pruebas |
| `shell-api.md` | Interfaz shell ↔ MFE, eventos de sesión | Definido |
| `openapi/bff-auth.yaml` | Navegador ↔ `bff`: `/bff/auth/password`, `/totp`, `/face/challenge`, `/face/verify`, `/face/enroll/challenge`, `/face/enroll`, `/logout`, `/bff/session` | Definido (cambio `huecos-spec-tabla-pr2`) |
| `openapi/auth-svc.yaml` | `bff` → `auth-svc`: factores, enrolamiento, revocación de sesión, perfil y aserción (ADR-0012) | Definido (cambio `huecos-spec-tabla-pr2`) |
| `openapi/auth-bio.yaml` | `auth-svc` → `bio-svc`: reto con propósito, verificación, enrolamiento, supresión | Definido (cambio `huecos-spec-tabla-pr2`) |
| `graphql/admin.graphql` | SDL del servicio GraphQL de administración (`/graphql/admin`) | Por escribir |
| `graphql/academico.graphql` | SDL del servicio GraphQL académico (`/graphql/academico`) | Por escribir |
| `graphql/biblioteca.graphql` | SDL del servicio GraphQL de biblioteca (`/graphql/biblioteca`) | Por escribir |

Orden recomendado: `bff-auth.yaml` y `auth-bio.yaml` primero (desbloquean el login), luego los SDL.
