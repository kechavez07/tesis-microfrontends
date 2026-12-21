# Plataforma universitaria con microfrontends y SSO biométrico facial {#presentacion-tutor}

La sesión se emite **en el servidor y solo tras ambos factores**. El navegador transporta una cookie opaca; el JWT existe únicamente detrás del BFF.

- D1: BFF único con cookie de sesión `__Host-sid`; ningún token llega al navegador.[](source:spec)
- D9: biometría como segundo factor, decidido en el servidor; el cliente (MediaPipe) solo guía al usuario.[](source:spec)
- D5: el BFF emite por cada llamada un JWT interno ES256 con `aud` único del servicio destino.[](source:spec)
- D10: solo embeddings cifrados AES-256-GCM, en un servicio biométrico aislado.[](source:spec)

@answer scope="Fuentes: docs/arquitectura/arquitectura_diagramas_tesis.md, ADR-0011 a ADR-0016, ADR-0018, ADR-0022 y ADR-0023"
@meta locale=es
@source spec title="Especificación de los 10 diagramas (docs/arquitectura/arquitectura_diagramas_tesis.md)"
@source adr0012 title="ADR-0012: identidad entre auth-svc y bff (docs/adr/ADR-0012-identidad-auth-svc-bff.md)"
@source adr0015 title="ADR-0015: composición con Web Components y manifiesto (docs/adr/ADR-0015-composicion-web-components-y-manifiesto.md)"

## ¿Qué decisiones base aplican a todos los diagramas? {#decisiones}

| ID | Decisión | Consecuencia en los diagramas |
| --- | --- | --- |
| D1 | **BFF único con cookie de sesión** `__Host-sid` (HttpOnly, Secure, SameSite=Strict, Path=/). Ningún token llega al navegador (RFC 10017 / BCP 212, OWASP Micro Frontend Security). | El navegador solo transporta la cookie opaca; el JWT existe únicamente detrás del BFF. |
| D2 | **Mismo origen por rutas**: `/` shell, `/sso`, `/admin`, `/academico`, `/biblioteca`, `/mf/{academico,biblioteca}/` (ADR-0015), `/bff/*`, `/graphql/{admin,academico,biblioteca}`. | Un solo dominio, un solo certificado TLS, sin CORS con credenciales. |
| D3 | **Contrato de llamada del shell**: `authFetch` / cliente GraphQL con `credentials: 'include'` + cabecera `X-CSRF-Token`. Angular usa un `HttpInterceptor` equivalente (apollo-angular). | El interceptor existe como contrato, no como portador de token. |
| D4 | **Logout y multipestaña** con `BroadcastChannel('auth')`. | Evento `session:ended` del shell hacia todos los MFE y pestañas. |
| D5 | **Tokens internos por servicio**: el BFF no reenvía la identidad del usuario tal cual; emite por cada llamada un JWT ES256, `typ=at+jwt`, vida ≤ 5 min y `aud` único del servicio destino. | Cada backend valida `alg`, `iss`, `aud`, `typ`, `exp` contra el JWKS interno del BFF y autoriza por rol (fallo cerrado). |
| D6 | **Red interna Docker**: solo el proxy inverso publica puertos (443/80→443). Backends, bases de datos y servicio biométrico sin puertos publicados. Zero Trust reducido y declarado (NIST SP 800-207A: REC-4/REC-5 cubiertos, REC-2/REC-3 parciales, REC-1 mTLS no cubierto). | Límites de confianza explícitos; mTLS y service mesh como trabajo futuro. |
| D7 | **GraphQL sin supergrafo (ADR-0011)**: cada servicio de dominio expone su propio esquema GraphQL; no hay federación ni gateway de composición. El BFF publica un endpoint por módulo (`/graphql/admin`, `/graphql/academico`, `/graphql/biblioteca`), valida la operación contra el SDL del módulo (`contracts/graphql/<módulo>.graphql`), aplica límites de profundidad y complejidad, emite el token interno con el `aud` de ese servicio y reenvía la operación. Normaliza los errores de la respuesta contra el catálogo cerrado `contracts/graphql/errores.json`: solo pasan los códigos del módulo, con su mensaje fijo (ADR-0023). La seguridad no depende de directivas GraphQL (no se usan `@authenticated`/`@requiresScopes`). | `/graphql/*` es el único prefijo de datos de negocio; cada MFE habla solo con el endpoint de su módulo. |
| D8 | **La imagen facial no viaja por GraphQL**: endpoint binario `multipart/form-data` dedicado `/bff/auth/face/*`. | Flujo biométrico separado del plano de datos de negocio. |
| D9 | **Biometría como segundo factor, decidido en el servidor**: contraseña (Argon2id) → sesión pendiente → reto de liveness con nonce de un solo uso → PAD pasivo (Silent-Face) + reto activo aleatorio → comparación ArcFace (DeepFace) → cookie de sesión solo tras ambos factores. Alternativa no biométrica TOTP. Detección de vida solo local (Silent-Face + reto activo); umbral τ configurable en `bio-svc`, calibrado con LFW en FMR 1/10 000; PAD medido con APCER/BPCER (ADR-0013). | El cliente (MediaPipe) solo guía al usuario; nunca decide. |
| D10 | **Plantillas biométricas**: solo embeddings cifrados AES-256-GCM, nunca imágenes; consentimiento explícito y revocable (LOPDP Ecuador). En el caso de estudio, aceptarlo y registrarse es condición de acceso (ADR-0016). | Servicio biométrico aislado en su propio segmento de red y su propia base de datos. |
| D11 | **Límite de intentos**: 5 fallos faciales consecutivos → espera de 30 s; 50 fallos acumulados → biometría deshabilitada, acceso solo por TOTP y reenrolamiento. | Estados de bloqueo en el ciclo de vida de sesión y en el modelo de datos. |
| D12 | **Base de datos por servicio** y auditoría con `correlation_id`, sin tokens ni biometría en logs. | Cada backend es dueño exclusivo de su almacén. |

@callout level=note title="ADR-0012: aserción auth-svc → bff"
| Tras los dos factores, `auth-svc` firma una aserción JWT ES256 propia con `typ=auth-assertion+jwt` y `aud=bff`. Vive ≤ 60 s, su `jti` es de un solo uso y su `amr` es `pwd` más `face` u `otp`. |
| El `bff` la verifica con `auth_assertion_public_key`. Antes de crear la sesión consume el `jti` en Redis con `SET NX EX`. Cualquier fallo devuelve un error genérico. Las dos claves son Docker secrets y se rotan a mano a la vez. |

@callout level=note title="ADR-0015: cómo se componen los módulos (S2 resuelto)"
| Académico (React) y Biblioteca (Angular) son custom elements, `<mf-academico>` y `<mf-biblioteca>`. El shell lee `/mf/<nombre>/manifest.json`, lo valida y carga el script con SRI; si algo falla, no monta el módulo. |
| SSO y Administración van por ruta: `/sso` es una aplicación propia y `/admin` es una zona de Next.js (Multi-Zones). |

@callout level=note title="ADR-0016: el registro del rostro es obligatorio"
| En el primer ingreso, y tras revocar el consentimiento, la sesión queda en `PENDIENTE_ENROLAMIENTO` hasta aceptar las condiciones y registrar el rostro. TOTP es el respaldo ante fallos, no una forma de evitar el registro. |

@callout level=note title="Tecnologías y tiempos decididos"
| React + Vite (shell), PostgreSQL 16 por servicio, Redis 7.4 como almacén de sesiones, Caddy 2 como proxy inverso. |
| Tiempos de sesión: inactividad 15 min, vida absoluta 8 h, sesión pendiente 5 min, enrolamiento pendiente 15 min, reto de liveness 60 s (SES-006, SES-007, AUT-001, SES-017, BIO-001). |

## ¿Qué contiene la plataforma? {#contexto}

@diagram architecture id=contexto-c4 source=fuentes/01-contexto.json title="1 · Contexto del sistema (C4 nivel 1)"

## ¿Cómo se separan los contenedores y las zonas de confianza? {#contenedores}

@diagram architecture id=contenedores-c4 source=fuentes/02-contenedores.json title="2 · Contenedores (C4 nivel 2)"

## ¿Cuándo nace la cookie de sesión? {#verificacion}

@diagram sequence id=login-verificacion source=fuentes/03c-verificacion.json title="3c · Login biométrico: verificación y sesión"

## ¿Existe algún camino a ACTIVA con un solo factor? {#ciclo}

@diagram lifecycle id=ciclo-autenticacion source=fuentes/08a-autenticacion.json title="8a · Ciclo de vida: autenticación de dos factores"

## ¿Dónde está cada diagrama? {#diagramas}

Rutas relativas a la carpeta `diagramas/`. Los cuatro anteriores están incrustados en esta página.

| # | Diagrama | Tipo | Archivos HTML |
| --- | --- | --- | --- |
| 1 | Contexto del sistema (C4 nivel 1) | Architecture | `01-contexto/01-contexto.html` |
| 2 | Contenedores (C4 nivel 2) | Architecture | `02-contenedores/02-contenedores.html` |
| 3 | Secuencia del login biométrico | Sequence | `03-login-biometrico/03a-contrasena.html` · `03b-rostro.html` · `03c-verificacion.html` |
| 4 | Secuencia de propagación de sesión | Sequence | `04-propagacion-sesion/04a-sesion-csrf.html` · `04b-token-interno.html` |
| 5 | Diagrama de flujo de datos para STRIDE (DFD) | Architecture (vista de conjunto) · Data Flow | `05-dfd-stride/05-dfd-stride.html` · `05a-autenticacion.html` · `05b-negocio-auditoria.html` |
| 6 | Modelo de datos | ERD | `06-modelo-datos/06-modelo-datos.html` |
| 7 | Registro / enrolamiento biométrico | Workflow | `07-enrolamiento/07-enrolamiento.html` · `07a-acceso-consentimiento-captura.html` · `07b-unicidad-cifrado-activacion.html` |
| 8 | Ciclo de vida de la sesión | Lifecycle | `08-ciclo-sesion/08a-autenticacion.html` · `08b-fallos-bloqueos.html` · `08c-sesion-activa-cierre.html` |
| 9 | Antes / después | Architecture Delta | `09-antes-despues/09-antes-despues.html` · `09-antes.html` · `09-despues.html` |
| 10 | Despliegue | Architecture | `10-despliegue/10-despliegue.html` · `10a-redes-servicios.html` · `10b-secretos-volumenes.html` |

## ¿Cómo se cerraron los pendientes de diseño? {#pendientes}

| Pendiente | Decisión | Diagramas afectados |
| --- | --- | --- |
| Carga de remotos y Next.js (spike S2) | Custom elements con manifiesto y SRI para Académico y Biblioteca; SSO y Administración por ruta ([ADR-0015](source:adr0015)) | 2, 4, 10 |
| Identidad entre `auth-svc` y `bff` | Aserción propia firmada ES256; OIDC queda como trabajo futuro ([ADR-0012](source:adr0012)) | 3 |
