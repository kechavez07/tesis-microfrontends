# Arquitectura de la solución — Plataforma universitaria con microfrontends y SSO biométrico facial

Especificación de los 10 diagramas para modelar en Archify. Cada sección es independiente: nombre, tipo, propósito, elementos, relaciones y lo que el diagrama debe dejar visible.

---

## 0. Decisiones base (aplican a todos los diagramas)

Estas decisiones salen de las cuatro cadenas de análisis (propagación de sesión, biometría, Zero Trust y GraphQL) y del análisis técnico de Proyecto_LoginSWS. Todos los diagramas deben ser coherentes con ellas.

| ID | Decisión | Consecuencia en los diagramas |
|---|---|---|
| D1 | **BFF único con cookie de sesión** `__Host-sid` (HttpOnly, Secure, SameSite=Strict, Path=/). Ningún token llega al navegador (RFC 10017 / BCP 212, OWASP Micro Frontend Security). | El navegador solo transporta la cookie opaca; el JWT existe únicamente detrás del BFF. |
| D2 | **Mismo origen por rutas**: `/` shell, `/sso`, `/admin`, `/academico`, `/biblioteca`, `/mf/{academico,biblioteca}/` (activos de los módulos montados, ADR-0015), `/bff/*`, `/graphql/{admin,academico,biblioteca}`. | Un solo dominio, un solo certificado TLS, sin CORS con credenciales. |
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

**Decididos:** carga de módulos (S2, ADR-0015): Académico y Biblioteca como custom elements con manifiesto y SRI en `/mf/<nombre>/`; SSO y Administración (Next.js, Multi-Zones) por ruta. Framework del shell (React + Vite), PostgreSQL 16 como motor por servicio, Redis 7.4 como almacén de sesiones, Caddy 2 como proxy inverso. Tiempos de sesión: inactividad 15 min (SES-006), vida absoluta 8 h (SES-007), sesión pendiente 5 min (AUT-001), reto de liveness 60 s (BIO-001).

**Nomenclatura usada en todos los diagramas**

| Nombre | Rol | Tecnología |
|---|---|---|
| `shell` | Host de composición, sesión de UI, router de nivel superior | React + Vite |
| `mf-sso` | MFE de login, enrolamiento y captura facial | React |
| `mf-admin` | MFE de administración | Next.js |
| `mf-academico` | MFE académico | React |
| `mf-biblioteca` | MFE de biblioteca y reservas | Angular |
| `edge-proxy` | Terminación TLS, HSTS, cabeceras de seguridad, enrutamiento por ruta (sin límite por IP: descartado, se limita por cuenta y por presesión (ADR-0018)) | Caddy 2 |
| `bff` | Sesión, CSRF, emisión de tokens internos, JWKS, enrutador GraphQL por módulo, endpoint biométrico binario | NestJS |
| `auth-svc` | Identidad, contraseña, TOTP, roles, contadores de intentos, consentimiento | FastAPI |
| `bio-svc` | Retos de liveness, PAD, extracción y comparación de embeddings, plantillas cifradas | FastAPI + DeepFace (ArcFace) + Silent-Face |
| `admin-svc` | Servicio GraphQL de administración | NestJS |
| `academico-svc` | Servicio GraphQL académico | Spring Boot (Spring for GraphQL) |
| `biblioteca-svc` | Servicio GraphQL de biblioteca | Laravel (Lighthouse) |
| `session-store` | Sesiones activas y pendientes, retos efímeros | Redis |
| `auth-db`, `bio-db`, `admin-db`, `academico-db`, `biblioteca-db` | Almacenes por servicio | PostgreSQL |

---

## 1. Contexto del sistema (C4 nivel 1)

**Tipo en Archify:** Architecture

**Propósito.** Mostrar la plataforma como una sola caja negra, quién la usa, con qué sistemas externos se relaciona y qué entra y sale de ella. Es el diagrama de alcance: fija la frontera del sistema que la tesis construye y evalúa.

**Elementos**

| Elemento | Tipo | Descripción técnica |
|---|---|---|
| Plataforma Universitaria con SSO Biométrico | Sistema (en alcance) | Aplicación web compuesta por microfrontends que ofrece autenticación única de dos factores (contraseña + rostro, alternativa TOTP) y acceso por rol a administración, gestión académica y biblioteca. |
| Estudiante | Persona | Consulta sus materias y notas; busca y reserva libros. Rol: `ESTUDIANTE`. |
| Docente | Persona | Consulta a los estudiantes de su semestre y registra sus notas; busca y reserva libros. Rol: `DOCENTE`. |
| Administrador | Persona | Gestiona usuarios, roles, asignación de semestre, estado de cuentas, revocación de sesiones y reenrolamiento biométrico. Rol: `ADMIN`. |
| Navegador con cámara web | Dispositivo del usuario | Contexto seguro (HTTPS) con acceso WebRTC `getUserMedia`; ejecuta los microfrontends. |
| Aplicación autenticadora TOTP | Sistema externo (dispositivo del usuario) | Genera códigos RFC 6238 como factor alternativo no biométrico. Sin conexión de red con la plataforma; relación indirecta a través del usuario. |
| Servidor SMTP institucional | Sistema externo | Envía notificaciones de seguridad: bloqueo de cuenta, desactivación de biometría, cambio de contraseña, revocación de consentimiento. |

**Relaciones**

| Origen → Destino | Etiqueta | Protocolo |
|---|---|---|
| Estudiante, Docente, Administrador → Plataforma | Se autentica (contraseña + rostro o TOTP) y opera según su rol | HTTPS (TLS 1.2+/1.3) vía navegador |
| Usuario → Aplicación TOTP | Lee el código de 6 dígitos cuando no usa biometría | Fuera de banda |
| Plataforma → Servidor SMTP | Notificaciones de eventos de seguridad | SMTP con STARTTLS, autenticado |

**Qué debe verse.** Una única caja central; cuatro actores humanos a la izquierda; sistemas externos a la derecha. Ninguna base de datos ni componente interno aparece en este nivel.

---

## 2. Contenedores (C4 nivel 2)

**Tipo en Archify:** Architecture

**Propósito.** Abrir la caja del nivel 1 y mostrar cada unidad desplegable, su tecnología, cómo se comunican y dónde están los límites de confianza. Es el diagrama que valida las decisiones D1–D12.

**Límites de confianza (zonas, dibujar como contenedores agrupadores)**

| Zona | Contenido | Nivel de confianza |
|---|---|---|
| Z0 — Internet / Navegador | Usuario, navegador, `shell`, `mf-sso`, `mf-admin`, `mf-academico`, `mf-biblioteca` (código JS ejecutándose en el cliente) | No confiable. Todo MFE tiene los mismos privilegios que el shell (OWASP). |
| Z1 — Borde (DMZ) | `edge-proxy`, servidores de activos estáticos de los MFE, servidor Next.js de `mf-admin` | Semi-confiable. Único punto con puertos publicados. |
| Z2 — Aplicación (red interna) | `bff` (con enrutador GraphQL por módulo), `session-store`, `auth-svc`, `admin-svc`, `academico-svc`, `biblioteca-svc` | Confiable condicionada: cada servicio valida token interno con `aud` propio. |
| Z3 — Enclave biométrico (red interna aislada) | `bio-svc`, `bio-db` | Máxima sensibilidad. Solo `auth-svc` puede alcanzarlo. |
| Z4 — Datos (red interna) | `auth-db`, `admin-db`, `academico-db`, `biblioteca-db` | Cada base solo accesible por su servicio dueño. |

**Contenedores**

| Contenedor | Zona | Tecnología | Responsabilidad |
|---|---|---|---|
| `shell` | Z0 | React + Vite | Carga remotos por ruta y por rol, expone `authFetch` y el cliente GraphQL configurado, mantiene en memoria el perfil y el token anti-CSRF (nunca un JWT), publica eventos por `BroadcastChannel`. |
| `mf-sso` | Z0 | React + MediaPipe Tasks Vision (WASM servido localmente, versión fijada, SRI) | Formularios de contraseña/TOTP, consentimiento, captura de fotogramas durante el reto. MediaPipe solo da retroalimentación visual; no decide. |
| `mf-admin` | Z0 + Z1 | Next.js (Multi-Zones bajo `/admin`) | Gestión de usuarios, roles, sesiones y reenrolamiento. Si usa SSR, el servidor Next.js reenvía la cookie al `bff` por red interna. |
| `mf-academico` | Z0 | React | Cursos, matrículas, calificaciones. |
| `mf-biblioteca` | Z0 | Angular + apollo-angular + `HttpInterceptor` | Catálogo, préstamos, reservas. |
| `edge-proxy` | Z1 | Caddy 2 | TLS, HSTS, CSP, `X-Content-Type-Options`, `Referrer-Policy`, `Permissions-Policy: camera=(self)`, enrutamiento por prefijo, límite de tamaño de cuerpo. Sin límite por IP, tampoco en el `bff`: se limita por cuenta y por presesión (ADR-0018). |
| `bff` | Z2 | NestJS | Sesión (Redis), validación CSRF (token sincronizador + verificación de `Origin`), emisión de tokens internos ES256 por `aud`, publicación de JWKS interno, enrutamiento GraphQL por módulo con validación contra el SDL del módulo, límites de profundidad/complejidad, introspección bloqueada en producción, endpoint binario `/bff/auth/face/*`. |
| `session-store` | Z2 | Redis (AUTH, sin puerto publicado) | Sesiones activas, sesiones pendientes de rostro, TTL de inactividad y absoluto. |
| `auth-svc` | Z2 | FastAPI | Usuarios, Argon2id, TOTP, roles y permisos, contadores de intentos y bloqueos, consentimiento, orquestación del segundo factor hacia `bio-svc`, emisión de aserción de autenticación al `bff`. |
| `bio-svc` | Z3 | FastAPI + DeepFace (ArcFace) + Silent-Face | Generación de retos con nonce, PAD pasivo, verificación del reto activo, control de calidad, extracción de embedding, comparación 1:1, unicidad 1:N en enrolamiento, cifrado/descifrado AES-256-GCM de plantillas. Las imágenes viven solo en memoria. |
| `admin-svc` | Z2 | NestJS (GraphQL propio) | Lógica administrativa; para cambios de usuarios/roles consume `auth-svc` vía `bff`. |
| `academico-svc` | Z2 | Spring Boot + Spring for GraphQL + Spring Security Resource Server | Esquema GraphQL académico. |
| `biblioteca-svc` | Z2 | Laravel + Lighthouse | Esquema GraphQL de biblioteca. |
| `auth-db` / `bio-db` / `admin-db` / `academico-db` / `biblioteca-db` | Z3/Z4 | PostgreSQL | Un almacén por servicio; credenciales distintas por servicio. |

**Relaciones (etiquetar cada flecha con protocolo y credencial)**

| Origen → Destino | Protocolo | Credencial / control |
|---|---|---|
| Navegador → `edge-proxy` | HTTPS 443 | Cookie `__Host-sid` (o `__Host-presid` durante el login) + `X-CSRF-Token` |
| `edge-proxy` → activos de `shell` y MFE | HTTP interno | Archivos estáticos inmutables con hash |
| `edge-proxy` → `bff` | HTTP interno | Reenvía cookie y cabeceras; añade `X-Request-Id` (correlation ID) |
| `bff` → `session-store` | RESP (Redis) | Contraseña de Redis |
| `bff` → `auth-svc` | HTTP/JSON y `multipart/form-data` (rostro) | JWT interno `aud=auth-svc` |
| `bff` (enrutador por módulo) → `admin-svc` / `academico-svc` / `biblioteca-svc` | GraphQL sobre HTTP POST, un endpoint por servicio | JWT interno con `aud` del servicio destino, ≤ 5 min |
| Backends → `bff` `/internal/jwks.json` | HTTP interno | Descarga y caché del JWKS (rotación por `kid`) |
| `auth-svc` → `bio-svc` | HTTP/`multipart` interno | JWT interno `aud=bio-svc`; único cliente permitido |
| Cada servicio → su base de datos | Protocolo PostgreSQL | Usuario de BD propio, mínimo privilegio |
| `auth-svc` → SMTP | SMTP STARTTLS | Credencial SMTP como Docker secret |

**Qué debe verse.** Las cinco zonas anidadas; el `bff` como único puente entre Z1 y Z2; `bio-svc` aislado y alcanzable solo desde `auth-svc`; ningún MFE apuntando directamente a un backend; el endpoint biométrico separado del flujo GraphQL.

---

## 3. Secuencia del login biométrico

**Tipo en Archify:** Sequence

**Propósito.** Demostrar que el segundo factor se impone en el servidor y que la credencial de sesión se emite solo después de contraseña + rostro. Corrige el hallazgo crítico #1 de LoginSWS (JWT emitido antes del rostro) y el #4 (liveness solo en el cliente).

**Participantes (de izquierda a derecha)**
Usuario · `mf-sso` (dentro del `shell`) · `edge-proxy` · `bff` · `session-store` · `auth-svc` · `bio-svc` · `auth-db` · `bio-db`

**Mensajes — flujo principal**

1. Usuario → `mf-sso`: ingresa correo y contraseña.
2. `mf-sso` → `bff`: `POST /bff/auth/password` `{email, password}` (JSON, HTTPS, mismo origen).
3. `bff` → `auth-svc`: verificar credencial (token interno `aud=auth-svc`, `sub=bff` solo en esta llamada, ADR-0018; `X-Request-Id`).
4. `auth-svc` → `auth-db`: leer usuario, hash Argon2id, estado de cuenta y contadores de bloqueo.
5. `auth-svc`: verificación Argon2id en tiempo constante; si la cuenta está bloqueada o la contraseña falla → respuesta genérica uniforme (sin enumeración).
6. `auth-svc` → `auth-db`: registrar `intento_autenticacion` (factor PASSWORD, resultado).
7. `auth-svc` → `bff`: `{user_ref, siguiente_factor: FACE | TOTP}` (TOTP si la biometría está deshabilitada o no enrolada).
8. `bff` → `session-store`: crear sesión pendiente `estado=PENDIENTE_ROSTRO`, TTL 300 s, sin roles cargados.
9. `bff` → `mf-sso`: `Set-Cookie: __Host-presid` (HttpOnly, Secure, SameSite=Strict, Max-Age=300). **No se emite ningún token de acceso.**
10. `mf-sso` → `bff`: `POST /bff/auth/face/challenge` (con `__Host-presid`).
11. `bff` → `session-store`: validar sesión pendiente.
12. `bff` → `auth-svc` → `bio-svc`: solicitar reto para `user_ref`.
13. `bio-svc` → `bio-db`: persistir `reto_liveness {nonce_hash, gesto aleatorio (p. ej. girar a la izquierda + parpadear), expira_en = +60 s, presesion_ref}`.
14. `bio-svc` → `mf-sso` (vía `auth-svc` y `bff`): `{challenge_id, nonce, instrucción, expira_en}`.
15. `mf-sso`: muestra la instrucción; MediaPipe guía encuadre y gesto (solo UX); captura N fotogramas JPEG (p. ej. 8–15) durante la ventana del reto.
16. `mf-sso` → `bff`: `POST /bff/auth/face/verify` `multipart/form-data {challenge_id, nonce, frames[]}`; tamaño máximo validado en `edge-proxy` y `bff`.
17. `bff` → `auth-svc` → `bio-svc`: reenvío binario (token interno `aud=bio-svc`).
18. `bio-svc` → `bio-db`: validar nonce (existe, pertenece al usuario y a la presesión, no expirado, no consumido) y marcarlo consumido atómicamente.
19. `bio-svc`: controles en orden, hasta el primer fallo (ADR-0017): exactamente una cara → sin celular → cara con landmarks → gesto del reto a través de la secuencia → PAD pasivo Silent-Face con la media de los fotogramas → embedding ArcFace (512-D).
20. `bio-svc` → `bio-db`: leer plantilla cifrada; descifrar AES-256-GCM en memoria con la clave del Docker secret (`key_id`, AAD = `usuario_id‖version_modelo`).
21. `bio-svc`: distancia coseno ArcFace (DeepFace) ≤ umbral τ calibrado (FMR 1/10 000, LFW) (ADR-0021); descartar fotogramas y embedding de la memoria.
22. `bio-svc` → `auth-svc`: `{pad_ok, reto_ok, match, puntaje}`, con `puntaje` = distancia coseno (nunca el embedding ni imágenes).
23. `auth-svc` → `auth-db`: registrar intento FACE; reiniciar contadores consecutivos; registrar auditoría.
24. `auth-svc` → `bff`: aserción firmada `{sub, roles, amr: ["pwd","face"], auth_time}`.
25. `bff` → `session-store`: eliminar sesión pendiente; crear sesión nueva con **identificador regenerado** (prevención de fijación de sesión), `estado=ACTIVA`, roles, `csrf_secret`, TTL inactividad 15 min, absoluto 8 h.
26. `bff` → `mf-sso`: `Set-Cookie: __Host-sid` (HttpOnly, Secure, SameSite=Strict, Path=/); `Set-Cookie: __Host-presid=; Max-Age=0`.
27. `shell` → `bff`: `GET /bff/session` → `{perfil, roles, csrfToken}` guardado solo en memoria.
28. `shell`: carga los MFE permitidos por rol y publica `session:started` por `BroadcastChannel`.

**Fragmentos alternativos (`alt`)**

| Condición | Comportamiento |
|---|---|
| Nonce inválido, expirado o reutilizado | 409 genérico; auditoría `NONCE_INVALIDO`; cuenta como intento fallido. |
| PAD fallido o gesto no coincide | Intento `FALLO_PAD`; respuesta genérica "verificación no superada"; no se revela qué control falló. |
| Rostro no coincide | Intento `FALLO_MATCH`; incrementa `fallos_consecutivos` y `fallos_acumulados`. |
| 5 fallos consecutivos | `bloqueado_hasta = ahora + 30 s`; nueva solicitud de reto rechazada hasta entonces. |
| 50 fallos acumulados | `biometria_deshabilitada = true`; notificación SMTP; el siguiente login exige TOTP y reenrolamiento asistido por administrador. |
| Factor alternativo TOTP | Pasos 10–22 sustituidos por `POST /bff/auth/totp` → `auth-svc` valida RFC 6238 con ventana ±1 paso y anti-replay; `amr: ["pwd","otp"]`. Sin rostro registrado o sin consentimiento vigente, la sesión queda en `PENDIENTE_ENROLAMIENTO`, no en `ACTIVA` (AUT-023, ADR-0016). |
| Sesión pendiente expirada (> 300 s) | 401; volver al paso 1. |

**Qué debe verse.** Que hasta el paso 26 el navegador no posee ninguna credencial con acceso a datos; que el nonce se emite y se consume en el servidor; que el embedding nunca sale de `bio-svc`.

---

## 4. Secuencia de propagación de sesión

**Tipo en Archify:** Sequence

**Propósito.** Mostrar cómo un microfrontend (caso: Biblioteca en Angular) realiza una operación autenticada sin conocer ningún token, y cómo el backend valida la identidad. Es la respuesta directa al riesgo de propagación de sesión en microfrontends heterogéneos.

**Participantes**
Usuario · `mf-biblioteca` (Angular) · `shell` · `edge-proxy` · `bff` (sesión + enrutador GraphQL) · `session-store` · `biblioteca-svc` (Laravel) · `biblioteca-db`

**Mensajes — flujo principal (consulta "mis reservas")**

1. Usuario → `mf-biblioteca`: abre "Mis reservas".
2. `mf-biblioteca` → `HttpInterceptor` / apollo-angular: construye la operación `query MisReservas`.
3. Interceptor: obtiene `csrfToken` del contrato del shell (`window.__shell.getCsrfToken()` o evento) y añade `X-CSRF-Token`; `withCredentials: true`.
4. `mf-biblioteca` → `edge-proxy`: `POST /graphql/biblioteca` (JSON, `Content-Type: application/json`), la cookie `__Host-sid` la adjunta el navegador.
5. `edge-proxy` → `bff`: reenvío + `X-Request-Id`.
6. `bff`: antes de consultar `session-store` (rechazo temprano y barato), verifica `Origin` igual al origen propio, método POST, `Content-Type` JSON (bloquea CSRF de peticiones "simples").
7. `bff` → `session-store`: busca `sid`; comprueba `estado=ACTIVA`, inactividad y expiración absoluta; renueva TTL de inactividad (expiración deslizante).
8. `bff`: después del paso 7, porque necesita el `csrf_secret` de la sesión, compara `X-CSRF-Token` con él (comparación en tiempo constante).
9. `bff`: resuelve el módulo por la ruta (`biblioteca`; módulo desconocido → 404), valida la operación contra `contracts/graphql/biblioteca.graphql`, aplica profundidad y complejidad, rechaza introspección en producción y persisted query si aplica.
10. `bff`: emite JWT interno ES256, cabecera `{alg: ES256, typ: at+jwt, kid}`, claims `{iss: https://bff.internal, sub, aud: biblioteca-svc, roles, amr, iat, exp ≤ iat + 300 s, jti}`.
11. `bff` → `biblioteca-svc` (alcanzado a través de `biblioteca-web`, nginx → php-fpm): `POST /graphql` solo con las cabeceras de la lista blanca —`Authorization: Bearer <token interno>`, `X-Request-Id` y `Content-Type`— y cuerpo `{query, variables, operationName}`; se descartan `Cookie`, `X-CSRF-Token`, `X-User-Id` y cualquier `Authorization` del navegador (TOK-015).
12. `biblioteca-svc`: middleware valida firma con JWKS en caché (refresca si el `kid` es desconocido), lista blanca de `alg` (ES256), `iss`, `aud = biblioteca-svc`, `typ`, `exp` (tolerancia de reloj ≤ 30 s) y `exp - iat ≤ 300`; fallo cerrado.
13. `biblioteca-svc`: autorización por rol y por propiedad del recurso (`reserva.usuario_ref = sub`, prevención de IDOR).
14. `biblioteca-svc` → `biblioteca-db`: consulta.
15. `biblioteca-svc` → `bff` → `edge-proxy` → `mf-biblioteca`: respuesta GraphQL. El `bff` conserva `data` y reconstruye cada error con un código de la lista del módulo y el mensaje del catálogo; descarta trazas, `locations` y cualquier otra extensión (ADR-0023).
16. `mf-biblioteca`: renderiza.

**Fragmentos alternativos (`alt`)**

| Condición | Comportamiento |
|---|---|
| Sesión expirada o revocada | `bff` responde **HTTP 401** (convención fijada: el `bff` no devuelve 200 con `UNAUTHENTICATED`). El interceptor notifica al `shell`; el `shell` publica `session:ended` por `BroadcastChannel`; todas las pestañas y MFE limpian estado y redirigen a `/sso`. |
| `Origin` ajeno o `Content-Type` no JSON (paso 6, sin consultar `session-store`); `X-CSRF-Token` inválido (paso 8) | 403; auditoría; sin llamada al servicio de dominio. |
| Token interno rechazado por el servicio | 401 interno → `bff` devuelve 502/500 genérico y registra el evento; nunca se reintenta con otra `aud`. |
| Rol insuficiente | 403 desde el servicio propagado como error GraphQL `FORBIDDEN`. |
| Error de dominio sin código o con un código fuera de la lista del módulo | El `bff` lo sustituye por `INTERNAL_SERVER_ERROR` con el mensaje del catálogo, conserva `data` y registra `domain_error_normalized` con `correlation_id` y el código saneado, sin mensaje (ADR-0023). `errors` mal formado → 502 genérico. |
| Logout (cualquier MFE) | el MFE llama a `shell.logout()` (`contracts/shell-api.md`) → `POST /bff/auth/logout` → `bff` elimina la sesión en Redis, expira la cookie y pide a `auth-svc` que registre `revocada_en` en `auth-db` → `session:ended` por `BroadcastChannel`. Si `auth-svc` falla, el logout responde 204 igualmente y se registra el error (SES-013; contrato `bff-auth`). |

**Variantes por stack (nota lateral del diagrama)**

| MFE | Mecanismo de adjunto de cookie + CSRF |
|---|---|
| React (`mf-sso`, `mf-academico`) | Apollo Client `HttpLink({ credentials: 'include' })` + link que añade `X-CSRF-Token`; error link que detecta 401. |
| Next.js (`mf-admin`) | Cliente: igual que React. SSR: el servidor Next.js reenvía la cookie entrante al `bff` por red interna. |
| Angular (`mf-biblioteca`) | `HttpInterceptor` (`withCredentials` + cabecera) usado por apollo-angular. |

**Qué debe verse.** El token interno nace y muere detrás del `bff`; el navegador solo envía la cookie opaca y el token anti-CSRF; el servicio de dominio nunca confía en el `bff` por posición de red sino por la validación del token; cada MFE solo alcanza el endpoint de su propio módulo.

---

## 5. Diagrama de flujo de datos para STRIDE (DFD)

**Tipo en Archify:** Data Flow

**Propósito.** Representar por dónde viajan los activos sensibles y dónde cruzan límites de confianza, como base para el modelado de amenazas STRIDE por elemento y por flujo.

**Activos sensibles a rastrear**

| Código | Activo | Clasificación |
|---|---|---|
| A1 | Contraseña en claro | Secreto de autenticación |
| A2 | Fotogramas faciales (JPEG) | Dato biométrico sensible (LOPDP) |
| A3 | Embedding facial (vector 512-D) | Dato biométrico sensible |
| A4 | Plantilla biométrica cifrada | Dato biométrico sensible (cifrado) |
| A5 | Cookie de sesión `__Host-sid` / `__Host-presid` | Credencial al portador |
| A6 | Token interno JWT | Credencial al portador, vida corta |
| A7 | Nonce de reto | Material anti-replay |
| A8 | Clave privada de firma ES256 / clave AES-GCM | Material criptográfico |
| A9 | Secreto TOTP | Secreto de autenticación |

**Entidades externas**
E1 Usuario · E2 Servidor SMTP · E3 retirado (ADR-0013)

**Procesos**
P1 Navegador (`shell` + MFE) · P2 `edge-proxy` · P3 `bff` (sesión, CSRF, emisor de tokens, enrutador GraphQL) · P4 `auth-svc` · P5 `bio-svc` · P6 Servicios GraphQL de dominio (`admin-svc`, `academico-svc`, `biblioteca-svc`)

**Almacenes de datos**
D1 `session-store` (Redis) · D2 `auth-db` · D3 `bio-db` · D4 Bases de dominio · D5 Registro de auditoría · D6 Docker secrets (claves A8, credenciales)

**Flujos (numerados, con activo y límite cruzado)**

| # | Origen → Destino | Activo | Límite cruzado |
|---|---|---|---|
| F1 | E1 → P1 | A1, captura de cámara | — (dentro del dispositivo) |
| F2 | P1 → P2 | A1 (login) / A2 + A7 (verificación) / A5 | **TB1 Internet → Borde** (TLS) |
| F3 | P2 → P3 | A1 / A2 + A7 / A5 | **TB2 Borde → Aplicación** |
| F4 | P3 ↔ D1 | Estado de sesión, `csrf_secret` | — |
| F5 | P3 → P4 | A1, A2 + A7, A6 (`aud=auth-svc`) | — |
| F6 | P4 ↔ D2 | Hash Argon2id, A9 cifrado, contadores, consentimiento | **TB4 Aplicación → Datos** |
| F7 | P4 → P5 | A2 + A7, A6 (`aud=bio-svc`) | **TB3 Aplicación → Enclave biométrico** |
| F8 | P5 ↔ D3 | A4, A7 (hash) | — (dentro del enclave) |
| F9 | D6 → P5 | Clave AES-GCM (`template_key`) y clave pública del token interno (`jwt_public_key`) | — (montaje local del secreto; no cruza la red) |
| F10 | P5 → P4 | Decisión `{pad_ok, reto_ok, match, puntaje}` — **A3 no sale** | **TB3** (salida) |
| F11 | P4 → P3 | Aserción firmada ES256 (`typ=auth-assertion+jwt`, `aud=bff`, ≤ 60 s; ADR-0012) | — |
| F12 | P3 → P1 | A5 (Set-Cookie) | **TB2 → TB1** |
| F13 | D6 → P3 | Clave privada ES256 del token interno y `auth_assertion_public_key` (ADR-0012) | — |
| F14 | P3 → P6 | Entrada: `POST /graphql/<módulo>` (cookie `__Host-sid` en P2→P3). P3 resuelve el módulo por la ruta (módulo desconocido → 404), valida la operación contra `contracts/graphql/<módulo>.graphql` y reenvía a un único servicio de dominio con A6 (`aud` de ese servicio). Sin supergrafo ni federación (ADR-0011) | — |
| F15 | P6 ↔ D4 | Datos de negocio | **TB4** |
| F16 | P3, P4, P5, P6 → D5 | Eventos con `correlation_id`, sin A1–A9 | — |
| F17 | P4 → E2 | Notificaciones sin datos sensibles | **TB5 Interno → Externo** |
| F18 | retirado (ADR-0013) | — | — |
| F19 | D6 → P4 | `auth_assertion_signing_key` (aserción ADR-0012), clave de A9 (`totp_key`) y credencial SMTP | — |

**Límites de confianza a dibujar**
TB1 Internet ↔ Borde · TB2 Borde ↔ Aplicación · TB3 Aplicación ↔ Enclave biométrico · TB4 Aplicación ↔ Datos · TB5 Sistema ↔ Externos

**Guía STRIDE por elemento (anotación del diagrama)**

| Elemento | Amenazas principales | Controles en la arquitectura |
|---|---|---|
| F2 / P1 | **S** foto, video, cámara virtual; **T** manipulación de fotogramas; **I** XSS en un MFE | PAD + reto activo con nonce en servidor; CSP; ningún token en JS; prueba documentada de inyección (OBS) como riesgo residual |
| P3 | **S** robo de cookie; **T** CSRF; **E** sesión pendiente usada como activa; **I** divulgación por errores de dominio (trazas, mensajes de excepción) | HttpOnly + SameSite=Strict + token CSRF + verificación de `Origin`; estado de sesión explícito; regeneración de `sid`; catálogo cerrado de errores y normalización en el `bff` (ADR-0023) |
| F5–F7 | **R** negación de intentos; **I** intercepción interna | Auditoría con `correlation_id`; red interna sin puertos publicados; token con `aud` único (mTLS no cubierto, declarado) |
| P5 / D3 | **I** fuga de biometría; **T** sustitución de plantilla | Solo embeddings cifrados AES-GCM con AAD; red aislada; único cliente `auth-svc`; imágenes solo en memoria |
| A6 / P6 | **S** reutilización lateral de token; **E** escalamiento por rol | `aud` por servicio, vida ≤ 5 min, validación estricta de claims, autorización por rol y propiedad |
| P4 | **D** fuerza bruta / agotamiento de cómputo biométrico | Contraseña: bloqueo por cuenta (`fallos_password`) y retardo de Argon2id; rostro: 5 fallos → 30 s, 50 → solo TOTP y reenrolamiento (D11); TOTP: 5 fallos eliminan la presesión (AUT-011) y 5 acumulados bloquean la cuenta 15 min (AUT-012); límite de tamaño de `multipart`; límite por IP: descartado (ADR-0018). Riesgo residual: *password spraying* y coste de Argon2id ante peticiones anónimas masivas |
| D6 | **I** exposición de claves | Docker secrets, rotación de JWKS con solapamiento, clave AES con `key_id` versionado |

**Qué debe verse.** El vector A3 (embedding) confinado dentro de TB3; A1 y A2 cruzando TB1–TB3 solo cifrados por TLS hasta su procesamiento; A5 como único activo que vuelve al navegador.

---

## 6. Modelo de datos

**Tipo en Archify:** ERD

**Propósito.** Definir las entidades de identidad, autorización, sesión y biometría, con dueño por servicio. Las relaciones entre bases distintas son **referencias lógicas** (identificador compartido), no claves foráneas físicas.

**Esquema `auth-db` (dueño: `auth-svc`)**

| Entidad | Atributos (tipo) | Claves y restricciones |
|---|---|---|
| `usuario` | `id` UUID · `email` CITEXT · `nombre_completo` VARCHAR(150) · `estado` ENUM(ACTIVO, SUSPENDIDO, BLOQUEADO) · `creado_en` TIMESTAMPTZ · `actualizado_en` TIMESTAMPTZ | PK `id`; UNIQUE `email` |
| `credencial_password` | `usuario_id` UUID · `hash` TEXT (Argon2id, parámetros embebidos) · `cambiado_en` TIMESTAMPTZ · `debe_cambiar` BOOLEAN | PK/FK `usuario_id` → `usuario.id` (1:1) |
| `factor_totp` | `id` UUID · `usuario_id` UUID · `secreto_cifrado` BYTEA · `key_id` VARCHAR · `activado_en` TIMESTAMPTZ · `ultimo_paso_usado` BIGINT | PK `id`; FK `usuario_id` UNIQUE (1:0..1); `ultimo_paso_usado` evita replay |
| `rol` | `id` SMALLINT · `codigo` ENUM(ESTUDIANTE, DOCENTE, ADMIN) (ADR-0022) · `descripcion` TEXT | PK `id`; UNIQUE `codigo` |
| `permiso` | `id` INT · `codigo` VARCHAR (p. ej. `biblioteca:reserva:crear`) | PK `id`; UNIQUE `codigo` |
| `rol_permiso` | `rol_id` · `permiso_id` | PK compuesta; FK a `rol` y `permiso` (N:M) |
| `usuario_rol` | `usuario_id` · `rol_id` · `asignado_por` UUID · `asignado_en` TIMESTAMPTZ | PK compuesta; FK a `usuario` y `rol` (N:M) |
| `sesion` | `id` UUID · `usuario_id` UUID · `sid_hash` CHAR(64) · `estado` ENUM(PENDIENTE_ROSTRO, PENDIENTE_TOTP, PENDIENTE_CAMBIO_PASSWORD, PENDIENTE_CONFIG_TOTP, PENDIENTE_ENROLAMIENTO, ACTIVA, EXPIRADA, REVOCADA) · `amr` TEXT[] · `ip` INET · `user_agent_hash` CHAR(64) · `creada_en` · `ultima_actividad` · `expira_absoluta` · `revocada_en` TIMESTAMPTZ · `motivo_revocacion` VARCHAR | PK `id`; FK `usuario_id`; índice `(usuario_id, estado)`. Registro de auditoría de la sesión; el estado autoritativo en tiempo real vive en Redis |
| `intento_autenticacion` | `id` BIGSERIAL · `usuario_id` UUID NULL · `factor` ENUM(PASSWORD, FACE, TOTP) · `resultado` ENUM(OK, FALLO_CREDENCIAL, FALLO_MATCH, FALLO_PAD, NONCE_INVALIDO, BLOQUEADO) · `puntaje_match` NUMERIC(5,4) NULL · `ip` INET · `correlation_id` UUID · `creado_en` TIMESTAMPTZ | PK `id`; FK `usuario_id` nullable (intentos sobre cuentas inexistentes); índice `(usuario_id, creado_en)` |
| `estado_bloqueo` | `usuario_id` UUID · `fallos_password` INT · `fallos_totp` INT · `cuenta_bloqueada_hasta` TIMESTAMPTZ NULL · `fallos_rostro_consecutivos` INT · `fallos_rostro_acumulados` INT · `bloqueado_hasta` TIMESTAMPTZ NULL · `biometria_deshabilitada` BOOLEAN | PK/FK `usuario_id` (1:1) |
| `consentimiento_biometrico` | `id` UUID · `usuario_id` UUID · `version_texto` VARCHAR · `finalidad` TEXT · `otorgado_en` TIMESTAMPTZ · `revocado_en` TIMESTAMPTZ NULL · `ip` INET · `evidencia_hash` CHAR(64) | PK `id`; FK `usuario_id` (1:N, histórico de versiones) |
| `auditoria` | `id` BIGSERIAL · `correlation_id` UUID · `actor_id` UUID NULL · `accion` VARCHAR · `recurso` VARCHAR · `resultado` VARCHAR · `servicio` VARCHAR · `creado_en` TIMESTAMPTZ | PK `id`; solo inserción (append-only) |

**Esquema `bio-db` (dueño: `bio-svc`)**

| Entidad | Atributos (tipo) | Claves y restricciones |
|---|---|---|
| `plantilla_biometrica` | `id` UUID · `usuario_ref` UUID · `embedding_cifrado` BYTEA · `iv` BYTEA(12) · `key_id` VARCHAR · `modelo` VARCHAR (ArcFace) · `version_modelo` VARCHAR · `dimension` SMALLINT (512) · `calidad` NUMERIC · `estado` ENUM(ACTIVA, REVOCADA) · `creada_en` · `revocada_en` TIMESTAMPTZ | PK `id`; referencia lógica a `usuario.id`; índice parcial UNIQUE `(usuario_ref) WHERE estado='ACTIVA'`; tag GCM incluido en `embedding_cifrado`; AAD = `usuario_ref‖version_modelo` |
| `reto_liveness` | `id` UUID · `usuario_ref` UUID · `presesion_ref` UUID · `nonce_hash` CHAR(64) · `gesto` VARCHAR · `emitido_en` · `expira_en` · `consumido_en` TIMESTAMPTZ NULL · `resultado` VARCHAR NULL | PK `id`; UNIQUE `nonce_hash`; consumo atómico (`UPDATE … WHERE consumido_en IS NULL AND expira_en > now()`) |
| `clave_cifrado` | `key_id` VARCHAR · `algoritmo` (AES-256-GCM) · `estado` ENUM(ACTIVA, SOLO_DESCIFRADO, RETIRADA) · `creada_en` · `retirada_en` | PK `key_id`; solo metadatos; el material está en Docker secret |

**Esquema `academico-db` (dueño: `academico-svc`; cambio `modulos-de-negocio`, ADR-0020)**

| Entidad | Atributos (tipo) | Claves y restricciones |
|---|---|---|
| `materia` | `id` UUID · `codigo` VARCHAR · `nombre` VARCHAR · `semestre` ENUM(PRIMERO, SEGUNDO) | PK `id`; UNIQUE `codigo` |
| `asignacion_semestre` | `usuario_ref` UUID · `perfil` ENUM(ESTUDIANTE, DOCENTE) · `semestre` ENUM(PRIMERO, SEGUNDO) · `nombre` VARCHAR(150) · `actualizada_en` TIMESTAMPTZ | PK `usuario_ref` (referencia lógica a `usuario.id`); `nombre` es copia para mostrar |
| `calificacion` | `estudiante_ref` UUID · `materia_id` UUID · `nota` NUMERIC(4,2) CHECK 0–10 · `registrada_por` UUID · `actualizada_en` TIMESTAMPTZ | PK `(estudiante_ref, materia_id)`; FK `materia_id`; `estudiante_ref` y `registrada_por` lógicas |

**Esquema `biblioteca-db` (dueño: `biblioteca-svc`; cambio `modulos-de-negocio`)**

| Entidad | Atributos (tipo) | Claves y restricciones |
|---|---|---|
| `libro` | `codigo` VARCHAR · `titulo` · `autor` · `anio` SMALLINT · `categoria` · `ejemplares` SMALLINT | PK `codigo`; cargado de `docs/datos/libros.json` |
| `reserva` | `id` UUID · `usuario_ref` UUID · `libro_codigo` VARCHAR · `estado` ENUM(ACTIVA, CANCELADA) · `creada_en` · `cancelada_en` TIMESTAMPTZ NULL | PK `id`; FK `libro_codigo`; `usuario_ref` lógica; índice `(usuario_ref, estado)`; reservar bloquea la fila de `libro` para respetar `ejemplares` y el máximo de 3 activas |

**Almacén `session-store` (Redis, dueño: `bff`) — estructura no relacional**

| Clave | Valor | TTL |
|---|---|---|
| `sess:{sid_hash}` | `{usuario_id, roles, estado, amr, csrf_secret, creada_en, expira_absoluta}` | Inactividad 900 s (deslizante), tope absoluto 8 h; en `PENDIENTE_ENROLAMIENTO`, tope absoluto 15 min desde su creación (SES-017) |
| `presess:{presid_hash}` | `{usuario_ref, siguiente_factor, creada_en}` | 300 s |
| `user_sessions:{usuario_id}` | Conjunto de `sid_hash` | Para revocación masiva (acción de admin) |

**Metadatos de firma (dueño: `bff`)**
`clave_firma`: `kid` · `alg` (ES256) · `jwk_publica` JSONB · `estado` ENUM(PUBLICADA, FIRMANDO, RETIRADA) · `activada_en` · `retirada_en` — la clave privada vive en Docker secret.

**Cardinalidades a dibujar**
`usuario` 1—1 `credencial_password` · `usuario` 1—0..1 `factor_totp` · `usuario` N—M `rol` (vía `usuario_rol`) · `rol` N—M `permiso` · `usuario` 1—N `sesion` · `usuario` 1—N `intento_autenticacion` · `usuario` 1—1 `estado_bloqueo` · `usuario` 1—N `consentimiento_biometrico` · `usuario` 1—0..1 `plantilla_biometrica` activa (referencia lógica, línea discontinua entre bases) · `usuario` 1—N `reto_liveness` (lógica) · `plantilla_biometrica` N—1 `clave_cifrado`.

**Qué debe verse.** Dos bases separadas con la frontera entre ellas; ninguna columna de imagen; contadores e intentos como entidades propias; consentimiento versionado.

---

## 7. Registro / enrolamiento biométrico

**Tipo en Archify:** Workflow

**Propósito.** Mostrar el proceso controlado para crear una plantilla biométrica: identidad previamente verificada, consentimiento LOPDP, captura con liveness, unicidad, cifrado y activación. Corrige los hallazgos #2, #6 y #10 de LoginSWS (fotos en repositorio, enrolamiento sin autenticación, oráculo de unicidad).

**Carriles (swimlanes)**
Usuario · `mf-sso` · `bff` · `auth-svc` · `bio-svc` · Administrador (solo para excepciones)

**Pasos**

1. **Inicio** — Usuario creado por el administrador (o importado) con contraseña temporal y `debe_cambiar = true`.
2. **Autenticación previa** — El usuario inicia sesión con contraseña y configura TOTP (factor de respaldo). En el primer ingreso la sesión queda en `PENDIENTE_ENROLAMIENTO` (AUT-021). El enrolamiento solo es accesible desde una sesión `PENDIENTE_ENROLAMIENTO` o `ACTIVA` con `amr` que incluya `pwd` + `otp` (BIO-012).
3. **Consentimiento LOPDP** — `mf-sso` muestra texto versionado: finalidad (autenticación), dato tratado (plantilla derivada, no imagen), base legal (consentimiento explícito), plazo de conservación, derecho de revocación y supresión, TOTP como respaldo ante fallos (no evita el registro, ADR-0016).
   - *Decisión:* ¿acepta? **No** → no se continúa: la sesión sigue en `PENDIENTE_ENROLAMIENTO` y solo queda cerrar sesión (BIO-013). **Sí** → `auth-svc` registra `consentimiento_biometrico` con versión, IP y hash de evidencia.
4. **Solicitud de reto** — `bff` → `auth-svc` → `bio-svc` genera reto con nonce (60 s) igual que en el login, con sesión `PENDIENTE_ENROLAMIENTO` (BIO-023) o `ACTIVA` (BIO-019).
5. **Captura** — `mf-sso` captura N fotogramas siguiendo el gesto; envío `multipart` a `/bff/auth/face/enroll`.
6. **Validación de reto y PAD** — `bio-svc` consume el nonce y ejecuta los controles 1–5 en el orden de ADR-0017: una cara, sin celular, cara con landmarks, gesto y PAD pasivo. La versión 1 no detecta mascarilla ni gafas de sol.
   - *Decisión:* ¿supera? **No** → registrar intento y volver a 4 (reto nuevo), máx. 3 por sesión de enrolamiento → al agotar, fin con aviso.
7. **Control de calidad** — Un solo rostro, pose frontal dentro de tolerancia, nitidez, iluminación, distancia interocular mínima.
   - *Decisión:* ¿calidad suficiente? **No** → volver a 4 con guía.
8. **Extracción** — Embedding ArcFace de 2–3 fotogramas de mejor calidad; promedio normalizado como plantilla.
9. **Unicidad 1:N** — Comparar contra todas las plantillas activas (descifrado en memoria; con caché cifrada en memoria del proceso si el volumen lo exige).
   - *Decisión:* ¿coincide con otra cuenta? **Sí** → no se revela la cuenta coincidente; se crea caso de revisión para el Administrador; respuesta genérica al usuario. **No** → continuar.
10. **Cifrado y persistencia** — AES-256-GCM con `key_id` activo, IV aleatorio de 96 bits, AAD = `usuario_ref‖version_modelo`; insertar `plantilla_biometrica` `ACTIVA` (si existía una anterior, pasa a `REVOCADA` en la misma transacción).
11. **Descarte** — Liberar fotogramas y embeddings en claro de la memoria; ninguna imagen se escribe a disco ni a logs.
12. **Activación** — `auth-svc` habilita el factor rostro para la cuenta; auditoría `ENROLAMIENTO_OK`; notificación SMTP. Si la sesión estaba en `PENDIENTE_ENROLAMIENTO`, pasa a `ACTIVA` con identificador regenerado (SES-018).
13. **Fin.**

**Versión 1 (ADR-0017).** Se enrola con una sola captura que supere los controles 1–5. El filtro de calidad del paso 7 (salvo «un solo rostro», que es el control 1), el promedio de varias capturas del paso 8 y la unicidad del paso 9 son mejoras posteriores.

**Flujos de excepción**

| Flujo | Descripción |
|---|---|
| Revocación del consentimiento | Usuario lo solicita → `consentimiento_biometrico.revocado_en` → `bio-svc` elimina físicamente la plantilla (supresión) → auditoría y fin de la sesión → el siguiente ingreso, tras contraseña + TOTP, exige aceptar las condiciones y registrar el rostro (BIO-018, ADR-0016). |
| Reenrolamiento tras 50 fallos | Requiere aprobación del Administrador y sesión con `pwd` + `otp`; reinicia `fallos_rostro_acumulados`. |
| Cambio de modelo (versión) | Plantillas antiguas quedan válidas hasta reenrolamiento; `version_modelo` impide comparar vectores de modelos distintos. |

**Qué debe verse.** Consentimiento antes de cualquier captura; enrolamiento imposible sin autenticación previa; el resultado de unicidad nunca devuelto al cliente; destrucción explícita de los datos en claro.

---

## 8. Ciclo de vida de la sesión

**Tipo en Archify:** Lifecycle

**Propósito.** Formalizar los estados de la sesión y las transiciones permitidas, incluidas las de bloqueo. Define qué puede hacer el cliente en cada estado.

**Estados**

| Estado | Credencial en navegador | Acceso permitido | Almacén |
|---|---|---|---|
| ANÓNIMO | Ninguna | Rutas públicas: `/sso`, activos estáticos | — |
| PENDIENTE_ROSTRO | `__Host-presid` | Solo `/bff/auth/face/challenge`, `/bff/auth/face/verify` y `/bff/auth/totp` | Redis `presess:*` (300 s) |
| PENDIENTE_TOTP | `__Host-presid` | Solo `/bff/auth/totp` | Redis `presess:*` (300 s) |
| PENDIENTE_CAMBIO_PASSWORD | `__Host-presid` | Solo `/bff/auth/password/cambio` | Redis `presess:*` (300 s) |
| PENDIENTE_CONFIG_TOTP | `__Host-presid` | Solo `/bff/auth/totp/configuracion` y `/bff/auth/totp/configuracion/confirmacion` | Redis `presess:*` (300 s) |
| PENDIENTE_ENROLAMIENTO | `__Host-sid` | Solo `/bff/session`, `/bff/auth/logout`, `/bff/auth/condiciones`, `/bff/auth/condiciones/aceptacion`, `/bff/auth/face/enroll/challenge` y `/bff/auth/face/enroll`; el resto, incluido `/graphql/*`, responde 403 (SES-015, SES-016) | Redis `sess:*` (máx. 15 min desde su creación, SES-017) |
| BLOQUEO_TEMPORAL | `__Host-presid` | Ninguno hasta `bloqueado_hasta` | `estado_bloqueo` |
| ACTIVA | `__Host-sid` | `/graphql/*`, `/bff/session`, `/bff/auth/logout`, enrolamiento | Redis `sess:*` |
| EXPIRADA | Cookie inválida | Ninguno → redirección a `/sso` | Registro en `sesion` |
| REVOCADA | Cookie inválida | Ninguno → redirección a `/sso` | Registro en `sesion` |
| BIOMETRÍA_DESHABILITADA | — (estado de cuenta) | Solo ruta TOTP + reenrolamiento | `estado_bloqueo` |
| CUENTA_BLOQUEADA | — (estado de cuenta) | Ninguno; termina a los 15 min (fallos de contraseña o de TOTP) o requiere Administrador (suspensión) | `estado_bloqueo.cuenta_bloqueada_hasta` o `usuario.estado` |

**Transiciones**

| Desde → Hacia | Disparador | Guardas / efectos |
|---|---|---|
| ANÓNIMO → PENDIENTE_ROSTRO | Contraseña válida | Biometría enrolada y no deshabilitada; crea `presid` |
| ANÓNIMO → PENDIENTE_TOTP | Contraseña válida | Sin plantilla, biometría deshabilitada o elección del usuario |
| ANÓNIMO → ANÓNIMO | Contraseña inválida | Incrementa `fallos_password`; respuesta uniforme |
| PENDIENTE_ROSTRO → ACTIVA | Rostro verificado (nonce + PAD + gesto + match) | Regenera identificador; `amr=[pwd,face]`; elimina `presid` |
| PENDIENTE_TOTP → ACTIVA | TOTP válido y no reutilizado | Con rostro registrado y consentimiento vigente; regenera identificador; `amr=[pwd,otp]` |
| PENDIENTE_TOTP → PENDIENTE_ENROLAMIENTO | TOTP válido y no reutilizado | Sin plantilla activa o sin consentimiento vigente (AUT-023); crea `sid`; `amr=[pwd,otp]` |
| ANÓNIMO → PENDIENTE_CAMBIO_PASSWORD | Contraseña temporal válida | `debe_cambiar = true` (AUT-015); crea `presid` |
| PENDIENTE_CAMBIO_PASSWORD → PENDIENTE_CONFIG_TOTP | Contraseña cambiada | Sin TOTP activado; si ya lo tenía, pasa a PENDIENTE_TOTP (AUT-016) |
| PENDIENTE_CONFIG_TOTP → PENDIENTE_ENROLAMIENTO | Primer código TOTP confirmado | Crea `sid`; `amr=[pwd,otp]`; elimina `presid` (AUT-021) |
| PENDIENTE_ENROLAMIENTO → ACTIVA | Condiciones aceptadas y rostro registrado | Regenera identificador y CSRF (SES-018); un enrolamiento fallido no cambia el estado (SES-019) |
| PENDIENTE_ENROLAMIENTO → ANÓNIMO | Logout o 15 min desde su creación | Se elimina `sess:*`, aunque haya actividad (SES-017) |
| PENDIENTE_ROSTRO → PENDIENTE_ROSTRO | Fallo de rostro < 5 consecutivos | Incrementa contadores |
| PENDIENTE_ROSTRO → BLOQUEO_TEMPORAL | 5.º fallo consecutivo | `bloqueado_hasta = +30 s` |
| BLOQUEO_TEMPORAL → PENDIENTE_ROSTRO | Transcurren 30 s y la presesión sigue vigente | — |
| PENDIENTE_ROSTRO → PENDIENTE_TOTP | Usuario elige alternativa | Mantiene `presid` |
| Cualquier pendiente → BIOMETRÍA_DESHABILITADA | Fallo acumulado n.º 50 | Notificación SMTP; ruta solo TOTP |
| Cualquier presesión (`presid`) → ANÓNIMO | TTL 300 s agotado o 5.º TOTP fallido en la presesión (AUT-011) | Se elimina `presid` |
| ACTIVA → ACTIVA | Petición válida | Renueva TTL de inactividad |
| ACTIVA → EXPIRADA | 15 min sin actividad o 8 h absolutas | `session:ended` por `BroadcastChannel` |
| ACTIVA → REVOCADA | Logout, revocación por Administrador, revocación de consentimiento | Elimina de Redis; `revocada_en`, `motivo_revocacion`; revoca todas las sesiones del usuario cuando aplica |
| Cualquiera → CUENTA_BLOQUEADA | Administrador suspende, o 5 fallos de contraseña o de TOTP (15 min; AUT-012, AUT-013) | La suspensión revoca las sesiones activas (ADM-006) |
| EXPIRADA / REVOCADA → ANÓNIMO | Siguiente petición | Cookie expirada |

**Qué debe verse.** Que no existe transición de ANÓNIMO a ACTIVA con un solo factor; que TOTP no evita el registro del rostro (ADR-0016); que los estados pendientes tienen acceso restringido a sus endpoints; que el bloqueo afecta a la cuenta, no solo a la pestaña.

---

## 9. Antes / después

**Tipo en Archify:** Architecture Delta

**Propósito.** Mostrar al tutor y al tribunal qué se corrigió respecto a Proyecto_LoginSWS, con trazabilidad a cada hallazgo del análisis técnico.

**Vista "Antes" — Proyecto_LoginSWS (monolito)**
SPA React + Vite (localStorage con JWT) → HTTP plano `localhost:8000` → API FastAPI monolítica (17 endpoints, 6 sin autenticación) → Firestore (`users`) + sistema de archivos local (`facial_data/` con JPEG) ; YOLOv8n como "liveness"; MediaPipe desde CDN `@latest`; parpadeo decidido en el cliente; Swagger expuesto.

**Vista "Después" — Arquitectura de la solución**
Shell + 4 MFE (mismo origen) → `edge-proxy` TLS → `bff` (cookie HttpOnly, CSRF, tokens internos, GraphQL por módulo) → `auth-svc` / servicios GraphQL de dominio → `bio-svc` aislado → bases por servicio; plantillas cifradas; Docker Compose con redes internas.

**Tabla de cambios (anotar cada cambio en el diagrama con su número de hallazgo)**

| Hallazgo LoginSWS | Antes | Después | Diagrama donde se evidencia |
|---|---|---|---|
| #1 Crítica — 2FA solo en el cliente | `/login` emite JWT de 30 min antes del rostro | Sesión pendiente sin acceso; cookie de sesión solo tras el segundo factor verificado en servidor | 3, 8 |
| #2 Crítica — Fotos reales en GitHub | JPEG en `facial_data/` versionado | Sin imágenes persistidas; solo embeddings cifrados en `bio-db` | 6, 7 |
| #3 Crítica — Anti-spoofing con IDs COCO erróneos | YOLOv8n detectando objetos | PAD pasivo Silent-Face + reto activo; métricas IAPAR por tipo de ataque | 3, 7 |
| #4 Crítica — Liveness solo en el navegador | Conteo de parpadeos en cliente | Reto aleatorio con nonce generado y validado en servidor | 3 |
| #5 Crítica — Clave JWT por defecto, DEBUG | `SECRET_KEY` por defecto | Claves ES256 y AES en Docker secrets; arranque falla si faltan | 10 |
| #6 Alta — `capture-registration` sin autenticación | Cualquiera añade su rostro a otra cuenta | Enrolamiento solo con sesión `pwd+otp` | 7 |
| #7 Alta — Cambio de contraseña sin la actual | `PUT /users/me` | Requiere la contraseña actual; solo existe en el primer ingreso (con sesión activa, trabajo futuro) | 8 |
| #8 Alta — IDOR en `GET /users/{id}` | Perfil de cualquier usuario | Autorización por rol y propiedad en cada servicio | 4 |
| #9 Alta — Sin rate limiting | Constante sin uso | Contadores por cuenta (rostro: 5 → 30 s; 50 → solo TOTP y reenrolamiento; contraseña y TOTP: 5 → 15 min); límite por IP: descartado (ADR-0018) | 3, 6, 8 |
| #10 Alta — Oráculo de unicidad | Devuelve UUID dueño del rostro | Unicidad interna; revisión manual; respuesta genérica | 7 |
| #11 Media — HTTP plano | Sin TLS | TLS en borde, HSTS | 2, 10 |
| #12 Media — JWT en localStorage | Robable por XSS | Ningún token en el navegador; revocación en servidor | 2, 4, 8 |
| #13 Media — Enumeración | Mensajes distintos | Respuestas y tiempos uniformes | 3 |
| #14 Media — Fuga de detalles | `str(e)` y rutas absolutas | Errores genéricos; detalle solo en auditoría con `correlation_id` | 4 |
| #15 Baja — Path traversal | `user_id` como carpeta | Sin sistema de archivos biométrico; UUID validado | 6 |
| #16 Baja — Supply chain | CDN `@latest` sin SRI; Swagger público | Activos locales con versión fijada y SRI; introspección/Swagger deshabilitados en producción | 2, 10 |
| Arquitectura | Monolito, un frontend | Shell + 4 MFE heterogéneos, BFF, 4 backends + servicio biométrico | 1, 2 |

**Qué debe verse.** Ambas vistas lado a lado con el mismo nivel de abstracción; componentes eliminados en rojo, añadidos en verde, modificados en ámbar; cada cambio etiquetado con su número de hallazgo.

---

## 10. Despliegue

**Tipo en Archify:** Architecture (perfil de despliegue)

**Propósito.** Mostrar la topología física en Docker Compose: servicios, redes, volúmenes, secretos y superficie expuesta.

**Nodo:** equipo local con Docker Engine + Docker Compose v2; la tesis se evalúa ahí (ADR-0014). El mismo compose se usa en el entorno de demostración (extra), un VPS con CD desde `main` fuera de la tesis.

**Redes Docker**

| Red | `internal` | Miembros | Propósito |
|---|---|---|---|
| `net-edge` | No | `edge-proxy`, `static-shell`, `static-sso`, `static-academico`, `static-biblioteca`, `mf-admin-next`, `bff` | Borde; única con salida al host |
| `net-app` | Sí | `bff`, `session-store`, `auth-svc`, `admin-svc`, `academico-svc`, `biblioteca-svc`, `biblioteca-web`, `mf-admin-next` (solo para SSR → `bff`) | Plano de aplicación |
| `net-bio` | Sí | `auth-svc`, `bio-svc`, `bio-db` | Enclave biométrico |
| `net-data-auth` | Sí | `auth-svc`, `auth-db` | Datos: una red por par servicio–BD, para que ningún servicio alcance la base de otro |
| `net-data-admin` | Sí | `admin-svc`, `admin-db` | Datos de administración |
| `net-data-academico` | Sí | `academico-svc`, `academico-db` | Datos académicos |
| `net-data-biblioteca` | Sí | `biblioteca-svc`, `biblioteca-db` (sin `biblioteca-web`, que está solo en `net-app`: mínimo privilegio, D6) | Datos de biblioteca |
| `net-egress` | No | `auth-svc` (SMTP) | Salida controlada a Internet |

**Servicios (contenedores)**

| Servicio | Imagen base | Puertos publicados | Redes | Volúmenes / secretos | Endurecimiento |
|---|---|---|---|---|---|
| `edge-proxy` | caddy 2 (alpine) | **443**, 80 (solo redirección) | `net-edge` | volúmenes con nombre `caddy-data` (`/data`) y `caddy-config` (`/config`): certificados automáticos de Caddy, CA interna en local (`SITE_ADDRESS=localhost`), ACME solo en el VPS | Usuario no root, `read_only` |
| `static-*` | nginx-unprivileged | Ninguno | `net-edge` | — | Activos inmutables |
| `mf-admin-next` | node LTS slim | Ninguno | `net-edge`, `net-app` | — | `NODE_ENV=production` |
| `bff` | node LTS slim | Ninguno | `net-edge`, `net-app` | secrets `jwt_signing_key`, `auth_assertion_public_key` (verifica la aserción de `auth-svc`, ADR-0012), `redis_password` | Introspección off, límites de complejidad |
| `session-store` | redis (alpine) | Ninguno | `net-app` | secret `redis_password` | `requirepass`, sin persistencia o AOF cifrado en disco del host |
| `auth-svc` | python slim | Ninguno | `net-app`, `net-bio`, `net-data-auth`, `net-egress` | secrets `auth_db_password`, `totp_key`, `smtp_password`, `auth_assertion_signing_key` (firma la aserción, ADR-0012), `auth_supresion_signing_key` (ADR-0019), `admin_password_inicial`, `semillas_password_inicial` | `docs_url=None`, DEBUG off, falla si falta secreto |
| `bio-svc` | python slim + pesos de modelos versionados en la imagen | Ninguno | `net-bio` | secrets `bio_db_password`, `template_key`, `jwt_public_key`, `auth_supresion_public_key` (ADR-0019) | Sin escritura de imágenes, límites de CPU/memoria |
| `admin-svc` | node LTS slim | Ninguno | `net-app`, `net-data-admin` | secret `admin_db_password` | — |
| `academico-svc` | eclipse-temurin JRE | Ninguno | `net-app`, `net-data-academico` | secret `academico_db_password` | `audiences` configurado en Resource Server |
| `biblioteca-svc` | php-fpm | Ninguno | `net-app`, `net-data-biblioteca` | secret `biblioteca_db_password` | `APP_DEBUG=false` |
| `biblioteca-web` | nginx delante de php-fpm | Ninguno | `net-app` | — | Sin acceso a `biblioteca-db` |
| `*-db` | postgres | Ninguno | `net-data-<módulo>`; `bio-db` en `net-bio` | volumen con nombre por base; secret de contraseña | Usuario de aplicación sin privilegios DDL |

**Elementos adicionales a dibujar**
- Docker secrets como almacén lateral conectado a cada consumidor.
- Volúmenes con nombre por base de datos (`pg-auth`, `pg-bio`, `pg-admin`, `pg-academico`, `pg-biblioteca`).
- Healthchecks y dependencias de arranque (`depends_on: condition: service_healthy`).
- Recolector de logs (stdout → driver de logs) con `correlation_id`.

**Qué debe verse.** Un único punto de entrada (443); todas las redes salvo `net-edge` y `net-egress` marcadas como internas; `bio-svc` y `bio-db` en su propia red; ninguna base de datos ni backend con puerto publicado; los secretos fuera de las variables de entorno y del repositorio.

---

## Pendientes que condicionan los diagramas

| Pendiente | Diagramas afectados | Cuándo se resuelve |
|---|---|---|
| ~~Mecanismo de carga de remotos y compatibilidad de Next.js~~ **Resuelto:** custom elements con manifiesto para Académico y Biblioteca; SSO y Administración por ruta, ver `docs/adr/ADR-0015-composicion-web-components-y-manifiesto.md` | 2, 4, 10 | Resuelto (spike S2, #52; ADR-0015) |
| ~~`auth-svc` como proveedor OIDC estándar o aserción propietaria al `bff`~~ **Resuelto:** aserción propia firmada ES256, ver `docs/adr/ADR-0012-identidad-auth-svc-bff.md` | 3 | Resuelto (ADR-0012, aceptado 2026-12-01) |
