# ADR-0019: token de supresión firmado por `auth-svc` para reintentar el borrado de plantillas

- **Estado:** aceptado
- **Fecha:** 2026-12-05
- **Decisiones afectadas:** D5 (token interno por servicio), D10 (biometría, consentimiento y supresión), D12 (base de datos por servicio)
- **Diagramas afectados:** 5 (DFD/STRIDE, flujo `auth-svc` → `bio-svc`), 6 (`bio-db`: `jti_supresion`) y 7 (fila «Revocación del consentimiento»)

## Contexto

La corrección aprobada el 5-dic en el issue #82 (cambio `openspec/changes/primer-ingreso-y-enrolamiento`, [BIO-026], [BIO-027]) dice que, si `bio-svc` falla al revocar el consentimiento, el consentimiento queda revocado en el acto y `auth-svc` **reintenta el borrado de la plantilla sin intervención del usuario hasta completarlo** (D10, LOPDP).

Los contratos fusionados en #36 no lo permiten:

- `contracts/token-interno/contrato.md`: el `bff` es el único emisor de tokens internos.
- `contracts/openapi/auth-bio.yaml`: `bio-svc` solo acepta el token `aud=bio-svc` del `bff`, que `auth-svc` reenvía (`X-Token-Bio`), con `exp - iat ≤ 300`.

Una tarea periódica de `auth-svc` no tiene una petición del usuario detrás y, por tanto, tampoco un token del `bff`. Sin una credencial propia, el reintento solo funcionaría si el usuario vuelve a entrar.

## Decisión

`auth-svc` firma, solo para su tarea de reintento, un **token de supresión** que `bio-svc` acepta en una sola ruta:

| Campo | Valor |
|---|---|
| Cabecera | `alg=ES256`, `typ=supresion+jwt` (distinto de `at+jwt` y de `auth-assertion+jwt`) |
| `iss` | `auth-svc` |
| `aud` | `bio-svc` |
| `sub` | `usuario_ref` (U) cuya plantilla se suprime |
| `creadas_antes` | `revocado_en` del consentimiento revocado; debe ser igual al parámetro `creadas_antes` de la ruta |
| `iat`, `exp` | `exp - iat ≤ 60` |
| `jti` | UUID aleatorio, de un solo uso |

Reglas de `bio-svc`:

1. Lo acepta **solo** en `DELETE /plantillas/{usuario_ref}?creadas_antes=…`, solo si `sub` es igual a `{usuario_ref}` y el claim `creadas_antes` es igual al parámetro. En cualquier otra ruta, con otro `sub` o con otro `creadas_antes`, responde 401.
2. **El borrado se limita a las plantillas anteriores a la revocación** (`creada_en < creadas_antes`), también con el token del `bff`. Un reintento que llega tarde (en curso mientras el usuario da un consentimiento nuevo y se enrola) no borra la plantilla nueva ([BIO-029]; hallazgo medio de `revisor-seguridad` en #113). Se prefiere a serializar el reintento con el reto de enrolamiento porque no necesita un bloqueo compartido entre `auth-svc` y `bio-svc` y sigue siendo idempotente. `auth-db` y `bio-db` corren en el mismo anfitrión y comparten reloj; además, una plantilla nueva exige antes un consentimiento nuevo, un reto y un enrolamiento, de modo que se crea siempre bastante después de `revocado_en`.
3. Valida, con fallo cerrado: `alg` en lista blanca (`ES256`), firma con la clave pública de supresión, `typ`, `iss`, `aud`, `exp` (tolerancia ≤ 30 s), `exp - iat ≤ 60` y `jti` no consumido. Guarda el `jti` en `bio-db` (`jti_supresion`, hasta `exp`) en la misma transacción que el borrado; un `jti` repetido responde 401.
4. Un token del `bff` (`typ=at+jwt`) sigue siendo válido en esa ruta, para la revocación y para el reto de enrolamiento ([BIO-025], [BIO-026]). Un token de supresión nunca es válido como token interno, ni al revés: cada esquema exige su `typ`, su `iss` y su clave.

**Clave nueva, no la de la aserción.** `auth-svc` firma con un par ES256 propio: `auth_supresion_signing_key` (en `auth-svc`) y `auth_supresion_public_key` (en `bio-svc`, `SUPRESION_PUBLIC_KEY_FILE`). Los Docker secrets los crea #86 (`infra`). Ningún servicio arranca si falta el suyo (R12). Motivos:

- **Una clave, un propósito** (NIST SP 800-57 Parte 1, §5.2). La clave de la aserción (ADR-0012) autentica usuarios ante el `bff`; esta solo autoriza borrados ante `bio-svc`. Separarlas impide que un fallo en la comprobación de `typ` o `aud` de un consumidor convierta un tipo de token en el otro.
- **Rotación independiente.** ADR-0012 rota la clave de la aserción reiniciando a la vez `auth-svc` y `bff`. Si `bio-svc` compartiera esa clave, cada rotación tocaría también `net-bio`, la zona más sensible (D6, D10). Con una clave propia, rotar la de supresión reinicia `auth-svc` y `bio-svc`, y un reintento que falle durante el reinicio se repite en el siguiente ciclo.
- **El coste es bajo.** Es un par más en `infra/secrets/generar.sh`, con el mismo patrón que `jwt_public_key` de `bio-svc`.

## Alternativas consideradas

| Alternativa | Por qué no |
|---|---|
| Reutilizar la clave de la aserción (ADR-0012) | Ahorra un secreto, pero mezcla dos propósitos en una clave, ata la rotación de `net-bio` a la de los logins y deja la separación entre tokens en manos de la comprobación de `typ` y `aud` de cada consumidor. |
| El `bff` hace el reintento con tokens que firma sin sesión | El emisor de tokens de usuario firmaría para un usuario sin ninguna sesión detrás, lo que debilita R4 más que esta decisión, y contradice la corrección del #82 («`auth-svc` lo reintenta»). |
| Reintentar solo mientras exista un token del usuario (durante la revocación y en el siguiente reto de enrolamiento) | No cambia contratos, pero si el usuario no vuelve la plantilla no se suprime nunca, y eso incumple D10 y la corrección aprobada. |
| `auth-svc` con acceso directo a `bio-db` | Rompe D12 (base de datos por servicio) y D10 (`bio-db` solo la usa `bio-svc`). |
| Usar `typ=at+jwt` con `iss=auth-svc` | `bio-svc` tendría que distinguir dos emisores de un mismo tipo de token; un `typ` propio hace que el rechazo sea una comparación exacta. |

## Consecuencias

- **Contratos.** `contracts/token-interno/contrato.md` (el `bff` sigue siendo el único emisor de **tokens internos**; se documenta la excepción y se remite a este ADR) y `contracts/openapi/auth-bio.yaml` 0.2.0 (esquema `tokenSupresion` y parámetro obligatorio `creadas_antes` en `DELETE /plantillas/{usuario_ref}`; el único llamador es `auth-svc`, que aún no está implementado). Escenarios [TOK-018] y [BIO-029].
- **Código.** `auth-svc`: firmador de tokens de supresión que solo usa la tarea de reintento. `bio-svc`: validador del esquema, comprobación de ruta y `sub`, tabla `jti_supresion` (migración de expansión, R13).
- **Infra (#86).** Docker secrets `auth_supresion_signing_key` y `auth_supresion_public_key`.
- **Diagramas.** 5: nuevo flujo autenticado `auth-svc` → `bio-svc` con su propia clave. 6: `bio-db.jti_supresion`. 7: reintento de la supresión pendiente. Los actualiza la tarea 12 del cambio.
- **Riesgo residual.** Quien comprometa `auth-svc` y su clave de supresión puede **borrar** plantillas de cualquier usuario durante la vida de los tokens que firme, pero no leerlas, enrolar ni verificar. Es la dirección que protege la privacidad. Su efecto (perder el factor facial) se recupera con TOTP y un reenrolamiento. Además, `auth-svc` comprometido ya podía pedir borrados con los tokens de usuario que reenvía.
