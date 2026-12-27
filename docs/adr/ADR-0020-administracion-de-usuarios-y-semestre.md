# ADR-0020: Administración de usuarios entre `auth-svc`, `admin-svc` y `academico-svc`

- **Estado:** Aceptado
- **Situación en `develop` (2026-12-21):** implementado. El `bff` expone `/internal/token/intercambio` y `/internal/sesiones/revocacion`, `admin-svc` los consume y `auth-svc` ofrece `/admin/usuarios*`; el cambio `modulos-de-negocio` está archivado.
- **Fecha:** 2026-12-10
- **Decisiones afectadas:** D5 (tokens internos por servicio: se añade el intercambio `admin-svc` → `auth-svc` en el `bff`), D7 (sin consultas entre módulos), D12 (base de datos por servicio y referencias por UUID lógico)
- **Diagramas afectados:** 2 (contenedores: `admin-svc` → `bff` interno), 4 (propagación: intercambio de token), 5 (DFD: flujos P6 → P3 → P4), 6 (modelo de datos: `academico-db` y `biblioteca-db`), 8 (ciclo de sesión: revocación por acción del administrador)
- **Cambio SDD:** `openspec/changes/archive/modulos-de-negocio/` (issues #84 y #85)

## Contexto

`docs/arquitectura/alcance-funcional.md` (§3 y §5) pide que el administrador cree usuarios con rol **y semestre**, cambie el rol o el semestre y desactive usuarios con revocación inmediata de sus sesiones. Hay tres huecos:

1. **Datos repartidos (D12, R10).** Los usuarios, sus roles y su estado viven en `auth-db`; el semestre vive en `academico-db`. Ningún servicio puede escribir en la base de otro y no hay consultas entre módulos (ADR-0011).
2. **`admin-svc` no puede llamar a `auth-svc` con el token que recibe.** El `bff` le entrega un token con `aud=admin-svc`; `auth-svc` rechaza cualquier `aud` distinto del suyo (R4). `services/admin-svc/CLAUDE.md` y el diagrama 2 dicen que `admin-svc` consume `auth-svc` «a través del `bff`», pero ningún contrato dice cómo.
3. **Las sesiones viven en Redis, cuyo dueño es el `bff`.** Desactivar al usuario en `auth-db` no invalida su `sess:{sid_hash}`: el `bff` seguiría emitiendo tokens con los roles guardados en la sesión.

## Decisión

1. **`mf-admin` orquesta el semestre con dos llamadas.** Primero `crearUsuario` en `/graphql/admin`, que devuelve `usuario.id`; después `asignarSemestre` en `/graphql/academico` con ese mismo UUID. El UUID lógico compartido es `usuario.id` de `auth-db`, el mismo valor que el claim `sub` del token interno. `academico-svc` guarda la asignación con ese UUID como clave y una copia del nombre para mostrarlo al docente; no consulta `auth-svc`. Si la segunda llamada falla, el usuario queda creado y sin semestre; `asignarSemestre` es idempotente y la pantalla la reintenta.
2. **Intercambio de token en el `bff` (RFC 8693, reducido).** `admin-svc` llama a `POST http://bff/internal/token/intercambio` (solo red interna; el `edge-proxy` bloquea `/internal/*`) con su token `aud=admin-svc` como `Authorization: Bearer` y pide `aud=auth-svc`. El `bff`:
   - valida el token recibido como cualquier consumidor (contrato del token interno, pasos 1–6) con `aud=admin-svc`;
   - exige `ADMIN` en `roles` y que `sid` corresponda a una sesión `ACTIVA` en Redis;
   - solo admite el par `admin-svc` → `auth-svc`; cualquier otro par es 403 sin firmar nada;
   - firma un token nuevo `aud=auth-svc` con el mismo `sub`, `roles`, `amr` y `sid`, `jti` nuevo, `act: {"sub": "admin-svc"}` y `exp` no posterior al del token recibido.
   `auth-svc` acepta sus endpoints de administración (`/admin/usuarios*`) solo con `ADMIN` en `roles` y `act.sub = admin-svc`.
3. **Revocación de sesiones por el `bff`.** Tras desactivar al usuario o cambiar su rol en `auth-svc`, `admin-svc` llama a `POST http://bff/internal/sesiones/revocacion` con su token `aud=admin-svc` (mismas comprobaciones que el punto 2) y el `usuario_id`. El `bff` borra todas las claves de `user_sessions:{usuario_id}`. El orden es fijo: primero `auth-svc` (desde ese momento el login del usuario falla), después el `bff`. Ambas operaciones son idempotentes; si la segunda falla, la mutación devuelve error y el administrador la repite.
4. **El cambio de rol también revoca las sesiones** del usuario afectado, porque la sesión guarda los roles con los que se emiten los tokens.
5. **La contraseña temporal la genera `auth-svc`** (aleatoria, que cumple la política de AUT-015), se guarda solo como hash Argon2id con `debe_cambiar = true` y se devuelve **una sola vez** en la respuesta de `crearUsuario`. Nunca se registra en logs (R11).

## Alternativas consideradas

| Alternativa | Por qué no |
|---|---|
| `admin-svc` llama a `academico-svc` para asignar el semestre | Es una llamada entre módulos que ADR-0011 excluye; además necesitaría otro intercambio de token y una transacción distribuida. |
| `admin-svc` replica usuarios en `admin-db` | Dos fuentes de verdad de la identidad; contradice D12. |
| El `bff` emite dos tokens (`admin-svc` y `auth-svc`) al reenviar a `/graphql/admin` | Rompe el `aud` único por llamada (D5) y entrega a `admin-svc` un token para `auth-svc` en cada operación, la necesite o no. |
| Endpoints REST `/bff/admin/*` del navegador a `auth-svc` | `/graphql/<módulo>` es el único camino de datos de negocio (R6). |
| `auth-svc` notifica la revocación al `bff` con una aserción propia (ADR-0012) | Añade un segundo uso a la clave de aserción y un endpoint de entrada en el `bff` firmado por otro emisor; el orquestador natural de la operación es `admin-svc`, que ya habla con el `bff`. |
| El administrador escribe la contraseña temporal | Contraseñas débiles o reutilizadas; la generación en el servidor garantiza la política. |

## Consecuencias

- **Contratos:** `contracts/token-interno/contrato.md` gana la sección «Intercambio» y el claim opcional `act`. `contracts/openapi/auth-svc.yaml` 0.3.0 gana `/admin/usuarios`, `/admin/usuarios/{usuario_id}/rol` y `/admin/usuarios/{usuario_id}/desactivacion`, y el contrato nuevo `contracts/openapi/bff-interno.yaml` 0.1.0 describe `/internal/token/intercambio` y `/internal/sesiones/revocacion`. Los SDL `admin.graphql` y `academico.graphql` reflejan los puntos 1, 4 y 5.
- **Seguridad:** el intercambio amplía la superficie del `bff`. Se acota a un par de audiencias, exige `ADMIN` y sesión `ACTIVA`, y su `exp` nunca supera al del token de origen. Las pruebas mínimas del contrato del token interno se aplican también al endpoint de intercambio.
- **Riesgo residual aceptado:** entre la desactivación en `auth-svc` y la revocación en el `bff`, una sesión abierta del usuario puede seguir usándose hasta que se repita la operación fallida o caduquen sus tokens (≤ 300 s después de la revocación). Queda registrado en auditoría con `correlation_id`.
- **Consistencia:** un usuario puede quedar sin semestre (fallo de la segunda llamada) o con un nombre desactualizado en `academico-db`. No hay operación de renombrado en el alcance, así que la copia no diverge en el prototipo.
