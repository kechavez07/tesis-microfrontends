# Arranque de la demo en local

Levanta el sistema sobre `infra/compose/docker-compose.yml` más `docker-compose.eval.yml` (imágenes `runtime` construidas aquí), sin `docker-compose.dev.yml` (ADR-0014). Solo `edge-proxy` publica puertos (R5). Todo lo de esta guía lo ejecuta la persona, desde la raíz del repositorio.

> **Límite actual.** La imagen `runtime` de `bio-svc` todavía no carga modelos faciales (#88, pendiente de las licencias de #61): rechaza toda captura. Como registrar el rostro es condición de acceso para todos los roles, también el administrador (ADR-0016), hoy se llega hasta ese paso y **no se entra a los módulos**. No se sustituye por un comparador de prueba (R7, R8).

## Requisitos
- Docker con Compose v2, `make`, `bash` y `openssl`.
- Puertos 80 y 443 libres. Si la pila de desarrollo está arriba, detenla con `docker compose -p plataforma stop` (conserva sus datos; `make down` los borra).

## Orden de arranque

```bash
make secretos                      # crea en .secrets/ los que falten; no sobrescribe
export BIO_UMBRAL_TAU=<valor>      # umbral facial; sin él no arranca nada
make up-eval
```

El valor de τ lo pones tú y no se versiona: es el calibrado (ADR-0013) o, mientras #73 siga abierto, el umbral por defecto de DeepFace para ArcFace con distancia coseno (ADR-0021).

`make up-eval` hace, en este orden, y se detiene en el primer fallo:

1. Construye las imágenes.
2. Arranca las cinco bases y espera a que estén sanas.
3. Ejecuta las migraciones (`auth`, `bio`, `admin`, `academico`, `biblioteca`) (R13).
4. Arranca el resto y espera a los healthchecks.
5. Comprueba que `bio-svc` no contiene el comparador de prueba.
6. Carga los usuarios ficticios y crea el primer administrador, `admin@universidad.test`.

Después abre `https://localhost`. El certificado lo firma la CA local de Caddy, así que el navegador avisa la primera vez.

## Usuarios

No hay contraseñas en el repositorio (R12). Cada una está en un archivo de `.secrets/` que creó `make secretos`; ábrelo tú y no lo copies a un chat, issue ni log.

| Cuentas | Contraseña temporal en |
|---|---|
| `admin@universidad.test` | `.secrets/admin_password_inicial` |
| `docente.primero`, `estudiante.primero.a`, `estudiante.primero.b`, `docente.segundo`, `estudiante.segundo.a`, `estudiante.segundo.b` (todas `@universidad.test`) | `.secrets/semillas_password_inicial` |

En el primer ingreso se pide cambiar la contraseña, configurar TOTP, aceptar las condiciones y registrar el rostro (ver el límite de arriba).

`make up-eval` ya crea estas cuentas. Para repetirlo o crear otro administrador (usa la misma contraseña temporal; las cuentas que ya existen no se tocan):

```bash
export SECRETS_DIR="$PWD/.secrets" REGISTRY=local TAG=ci
COMPOSE_EVAL="docker compose -f infra/compose/docker-compose.yml -f infra/compose/docker-compose.eval.yml"
$COMPOSE_EVAL exec -T auth-svc python -m app.seed_users
$COMPOSE_EVAL exec -T auth-svc python -m app.crear_admin --email <correo>
```

## Estado y registros

Con las mismas variables del bloque anterior y `BIO_UMBRAL_TAU` exportada:

```bash
$COMPOSE_EVAL ps
$COMPOSE_EVAL logs --tail 100 auth-svc
```

## Apagar

```bash
make down-eval                     # conserva los datos
```

Las bases guardan la contraseña con la que se crearon. No borres ni regeneres `.secrets/` mientras existan sus volúmenes, y arranca siempre desde la misma copia del repositorio (o exporta `SECRETS_DIR` con la ruta de la original): el proyecto `plataforma-eval` y sus volúmenes son los mismos para todas las copias.
