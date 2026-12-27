---
paths:
  - "infra/**"
  - ".github/**"
  - "Makefile"
  - ".gitignore"
  - ".gitattributes"
  - ".editorconfig"
  - "apps/*/Dockerfile"
  - "services/*/Dockerfile"
  - "services/*/Dockerfile.*"
  - "apps/*/.dockerignore"
  - "services/*/.dockerignore"
  - "apps/*/nginx.conf"
  - "services/*/docker/**"
  - "scripts/ci_*"
  - "scripts/verificar_pr.sh"
---

# Aprendizajes del rol infra

Memoria de este rol: solo la cargan las sesiones que trabajan en su zona. Se versiona y se revisa en el PR.
Añade únicamente lo verificado y reutilizable, una línea por aprendizaje:
`- AAAA-MM-DD · #issue · aprendizaje`

- 2026-12-01 · #28 · El healthcheck de `biblioteca-svc` (php-fpm) usa `cgi-fcgi` (paquete `fcgi`) y `docker/php-fpm-ping.conf`; `/ping` no es accesible a través de `biblioteca-web`.
- 2026-12-01 · #28 · Las versiones de imagen se fijan tras comprobarlas con `docker manifest inspect` y `--version` (R15); `infra/tests/test_versiones.py` las vigila y la de Caddy está duplicada en `infra/edge/Dockerfile` y `scripts/verificar_repo.sh`.
- 2026-12-01 · #28 · Las escrituras por Bash (`sed -i` masivo, `python3 - <<EOF`) se saltan `ownership.py` y `tdd_gate.py`: edita solo con Edit/Write dentro de tu zona y pide al coordinador lo que quede fuera (ver #29).

- 2026-12-10 · #86 · `compose config` no detecta variables que faltan: `infra/tests/test_variables_compose.py` las extrae de los cargadores de configuración, y conviene arrancar los servicios con `docker compose -p <aislado> up --wait`.
- 2026-12-10 · #55 · En nginx un `return 404` toma el `Content-Type` de la extensión pedida: para un 404 en texto plano hace falta `types {}` junto a `default_type text/plain`.
- 2026-12-10 · #171 · Una app que usa `packages/*` los recibe por un contexto con nombre (`build_contexts` en `unidades.json`, `additional_contexts` en Compose): su `.dockerignore` sigue aplicando; cada paquete nuevo necesita su `COPY --from=packages` en el `Dockerfile`.
- 2026-12-13 · #129 · `nginx-unprivileged` trae su `index.html` y `50x.html`: una imagen solo de activos debe vaciar `/usr/share/nginx/html` antes del `COPY`.
- 2026-12-13 · #188 · El job `aceptacion` solo corre en PR a `main`: un cambio en él se comprueba antes reproduciendo sus pasos con `docker compose -p <aislado>` sobre los compose base y ci.
- 2026-12-21 · #106 · Un objetivo de Makefile que orquesta Compose se prueba sin Docker con un `docker` falso en `PATH` que registra los argumentos; un bucle `for` de migraciones necesita `|| exit 1` o solo cuenta la última.
- 2026-12-23 · #29 · `generar.sh` se prueba con un `openssl` falso en `PATH`: se ejercita el script sin crear secretos reales.
- 2026-12-21 · #66 · Sobre el compose base o eval nadie pasa de `PENDIENTE_ENROLAMIENTO`: la imagen `runtime` de `bio-svc` no tiene modelos (#88) y el rostro es obligatorio también para el administrador (ADR-0016).
- 2026-12-23 · #77 · En `ci.yml`, `infra/tests` completo solo corre en el job `borde` (condicional): una prueba que deba ejecutarse en cada PR va en el job `repositorio`; y un ID de escenario de ejemplo en una prueba se concatena o `trazabilidad.py` lo cuenta.
- 2026-12-23 · #343 · `compose pull` con `pull_policy: never` sale con 0 aunque la imagen no exista: quien dependa de una imagen cargada a mano la comprueba con `docker image inspect`, y `image prune -af` la borra si no se excluye por `LABEL`.
- 2026-12-23 · #343 · En Actions, un job sin función de estado en su `if` se omite cuando cualquier ancestro se omitió; y `jq` sin `-n` ni archivo de entrada no emite nada con la entrada estándar vacía.
- 2026-12-25 · #360 · `build-push-action` sube un artefacto `.dockerbuild` por construcción salvo con `DOCKER_BUILD_RECORD_UPLOAD: false`; una entrada vacía en `cache-from`/`cache-to` la desactiva. `bio-svc` no usa ninguna de las tres cosas (sus imágenes no salen del runner).
- 2026-12-26 · #373 · El runner trae `outbound-proxy` en 127.0.0.2:443 desde el arranque (actions/runner-images#15496): impide publicar en 0.0.0.0:443, no en 127.0.0.1:443. Docker Desktop no lo reproduce (el motor vive en otra VM): hace falta un `dockerd` nativo.
- 2026-12-26 · #373 · Para sustituir una lista heredada en Compose se usa `!override`; `yaml.safe_load` no lo entiende: las pruebas leen con `infra/tests/compose_yaml.py`.
- 2026-12-26 · #373 · En WSL, si `test_manifiesto.py` falla con `error getting credentials`, ejecútalo con un `DOCKER_CONFIG` temporal vacío que enlace `cli-plugins`.
- 2026-12-24 · #343 · La última etapa de un Dockerfile es la que produce un `docker build` sin `--target`, y hereda los `LABEL` de su base: una etapa de prueba sobrescribe la etiqueta y el despliegue comprueba el contenido de la imagen, no solo que exista.\n