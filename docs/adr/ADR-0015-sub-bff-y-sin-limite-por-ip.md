# ADR-0015: `sub=bff` en la llamada de contraseña y sin límite por IP en `/bff/auth/*`

- **Estado:** aceptado
- **Fecha:** 2026-12-05
- **Decisiones afectadas:** D5 (token interno por servicio), D11 (bloqueos), D6 (borde)
- **Diagramas afectados:** 3 (login, paso 3), 5 (DFD/STRIDE, fila P4) y 8 (ciclo de sesión, transiciones de TOTP)

## Contexto

El cambio SDD `openspec/changes/huecos-spec-tabla-pr2` (issue #36, PR #108) dejó dos decisiones que modifican un contrato o descartan un control de seguridad y que, por eso, necesitan su propio ADR (`contracts/README.md`).

1. **`sub` en la llamada de contraseña.** `contracts/token-interno/contrato.md` exigía que `sub` fuera el UUID de `usuario.id` en todo token interno. En `POST /password` de `auth-svc` el usuario todavía no está identificado: es justo la llamada que lo identifica. El contrato no se podía cumplir.
2. **Límite por IP en `/bff/auth/*`.** El STRIDE de P4 lo tenía «pendiente (#36)». El `Caddyfile` no lo configura y la imagen `caddy:2` no trae un módulo de rate limiting. La tesis se evalúa en local (ADR-0014): todo el tráfico llega a `edge-proxy` desde la pasarela de Docker, con una sola IP, y lo mismo pasa detrás del NAT de una red universitaria.

## Decisión

1. **`sub=bff` solo en `POST /password`.** En esa única llamada, el `bff` emite el token interno con `sub = "bff"` (el identificador del cliente, como en RFC 9068 §2.2 cuando no hay usuario), `roles = []` y sin `amr`. `auth-svc` acepta `sub=bff` solo en `POST /password`. Cualquier otro endpoint de cualquier consumidor (`auth-svc`, `bio-svc`, `admin-svc`, `academico-svc`, `biblioteca-svc`) lo rechaza con 401 (TOK-016).
2. **Sin límite por IP; en su lugar, límites por cuenta y por presesión.** No se añade límite de peticiones por IP ni en el `bff` ni en `edge-proxy`. La fuerza bruta se frena con controles que no dependen de la IP:
   - Contraseña: bloqueo por cuenta (5 fallos → 15 min, #82), coste de Argon2id y respuesta uniforme (AUT-004).
   - TOTP: 5 fallos en una presesión la eliminan (AUT-011) y 5 fallos acumulados en la cuenta la bloquean 15 min (AUT-012). Sin el contador por cuenta, quien conoce la contraseña abriría presesiones nuevas sin límite.
   - Rostro: 5 fallos → 30 s y 50 → solo TOTP (D11), más el límite de tamaño de `multipart`.

## Alternativas consideradas

| Alternativa | Por qué no |
|---|---|
| `sub` opcional en el token de la llamada de contraseña | RFC 9068 exige `sub`, y hacerlo opcional obliga a cada consumidor a tratar un token sin sujeto. Con `sub=bff` la regla es una comparación exacta en un solo endpoint. |
| `sub` = UUID nulo (`00000000-…`) | Pasa la validación de formato UUID de los servicios de dominio: un error en la regla de rechazo dejaría pasar un token sin usuario. `bff` no es un UUID y falla en cualquier validación de `sub`. |
| Llamada de contraseña sin token interno, protegida solo por la red | Contradice el fallo cerrado de D5: cualquier contenedor de `net-app` podría usar `auth-svc` para probar contraseñas. |
| Límite por IP en el `bff` (p. ej. un *throttler* sobre Redis) | En el entorno de evaluación todos los clientes comparten IP: o frena las pruebas de carga (k6) y de aceptación (Playwright), o se pone tan alto que no protege. No se puede medir. |
| Límite por IP en `edge-proxy` con un módulo de Caddy | Exige construir y mantener una imagen propia (`xcaddy`) para un control que, por lo mismo, tampoco se puede medir en local. |

## Consecuencias

- `contracts/token-interno/contrato.md` ya recoge `sub=bff` y que `amr` no va en las llamadas de contraseña y presesión (PR #108). `contracts/openapi/auth-svc.yaml` marca `POST /password` como el único endpoint con `sub=bff`.
- Cada consumidor del token interno añade una prueba de rechazo de `sub=bff` (TOK-016; tareas 6 y 9 de `huecos-spec-tabla-pr2`). Se suma a las «Pruebas mínimas» del contrato del token.
- `auth-svc` mantiene `estado_bloqueo.fallos_totp` y un contador de fallos por presesión (AUT-011, AUT-012).
- En el diagrama 5, la fila P4 pasa de «límite por IP en el `bff`: pendiente (#36)» a «descartado (ADR-0015)», con el límite de TOTP como control añadido.
- **Riesgo residual (va a Limitaciones de la tesis):** el *password spraying* (una contraseña probada contra muchas cuentas) no lo frena un bloqueo por cuenta, y nada limita el coste de CPU de Argon2id ante peticiones anónimas masivas.
- **Trabajo futuro:** límite por IP en el borde cuando haya un despliegue con IPs reales (el VPS de ADR-0014), con `trusted_proxies` explícito para no fiarse del `X-Forwarded-For` que envíe el cliente.
- Un bloqueo de 15 min por TOTP puede servir para bloquear a otro usuario, pero exige conocer su contraseña. Se acepta, igual que en el bloqueo por contraseña.
