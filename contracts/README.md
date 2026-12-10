# Contratos

Fuente de verdad entre piezas. Solo el subagente `arquitecto` (o el coordinador) los modifica, y cada cambio lleva un ADR en `docs/adr/`.

| Archivo | Contenido | Estado |
|---|---|---|
| `token-interno/contrato.md` | JWT interno ES256 por `aud`, regla del emisor por estado de sesión, JWKS, validación obligatoria | Definido |
| `pact/bff-<svc>.json` | Pacts que genera el `bff` (consumidor) y verifica cada servicio (proveedor) | Se generan con las pruebas |
| `shell-api.md` | Interfaz shell ↔ MFE, eventos de sesión, sesión pendiente de enrolamiento, `window.__shell`, montaje, puente del historial, excepciones por ruta de `/sso` y `/admin` (ADR-0015) | Definido |
| `manifiesto.md` | Registro de módulos del shell, `manifest.json` de `/mf/<nombre>/` con SRI, publicación y carga (ADR-0015) | Definido (cambio `composicion-web-components`) |
| `openapi/bff-auth.yaml` | Navegador ↔ `bff`: `/bff/auth/password`, `/password/cambio`, `/totp`, `/totp/configuracion`, `/totp/configuracion/confirmacion`, `/face/challenge`, `/face/verify`, `/face/enroll/challenge`, `/face/enroll`, `/condiciones`, `/condiciones/aceptacion`, `/consentimiento/revocacion`, `/logout`, `/bff/session`; estados y lista blanca de `PENDIENTE_ENROLAMIENTO` | 0.2.0 (cambios `huecos-spec-tabla-pr2` y `primer-ingreso-y-enrolamiento`) |
| `openapi/auth-svc.yaml` | `bff` → `auth-svc`: factores, primer ingreso, enrolamiento, condiciones y consentimiento, revocación de sesión, perfil y aserción (ADR-0012) | 0.2.0 (cambios `huecos-spec-tabla-pr2` y `primer-ingreso-y-enrolamiento`) |
| `openapi/auth-bio.yaml` | `auth-svc` → `bio-svc`: reto con propósito, verificación, enrolamiento, supresión (con token de supresión, ADR-0019) | 0.2.0 (cambios `huecos-spec-tabla-pr2` y `primer-ingreso-y-enrolamiento`) |
| `graphql/admin.graphql` | SDL del servicio GraphQL de administración (`/graphql/admin`) | Por escribir |
| `graphql/academico.graphql` | SDL del servicio GraphQL académico (`/graphql/academico`) | Por escribir |
| `graphql/biblioteca.graphql` | SDL del servicio GraphQL de biblioteca (`/graphql/biblioteca`) | Por escribir |

Orden recomendado: `bff-auth.yaml` y `auth-bio.yaml` primero (desbloquean el login), luego los SDL.
