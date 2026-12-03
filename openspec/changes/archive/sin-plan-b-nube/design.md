# Diseño: sin plan B en la nube y tesis evaluada en local

La decisión, sus alternativas y consecuencias están en ADR-0013 y ADR-0014. Este diseño solo fija qué pieza cambia.

## Piezas afectadas

| Pieza | Qué cambia |
|---|---|
| `scripts/ci_compose.py` (tarea 5a) | `[PLT-004]`: `bio-svc` y `bio-db` solo en `net-bio` (hoy acepta también `net-egress`). Prueba que falle primero con `bio-svc` en `net-egress`. No comprueba `docker-compose.dev.yml`. |
| `scripts/ci_compose.py` y trabajo `compose-valido` (tarea 5b) | `[PLT-011]`: modo `--dev` que valida base + `docker-compose.dev.yml`: solo `edge-proxy` y las `*-db` publican, y las `*-db` solo en `127.0.0.1`. Prueba que falle primero con una `*-db` publicada en `0.0.0.0` y con un servicio que no es base publicando. `compose-valido` lo ejecuta sobre base + dev; base, ci y prod siguen comprobándose contra `PLT-001`. |
| `infra/compose/docker-compose.yml` (tarea 5a) | Se borra el comentario «+ net-egress solo si se activa plan B (AWS) con ADR» de `bio-svc` y «gateway» pasa a `bff` en los comentarios. Sin cambio de redes: `bio-svc` ya está solo en `net-bio`. |
| `infra/CLAUDE.md` | Cita la excepción de `docker-compose.dev.yml` fijada en ADR-0014 (punto 5 de su Decisión). |
| `docs/arquitectura/**` | Por ADR-0013: diagramas 00, 01, 03c, 05, 07, 07a, 07b, 10 y 10a sin AWS y sin τ «pendiente»; D9 sin plan B; tabla de pendientes sin τ/PAD ni plan B. Por ADR-0014 y la tarea 2 (no por ADR-0013): quitar «propuesta» de las tecnologías decididas en los diagramas donde aparezca y añadir la nota de que la evaluación es local. |
| `services/bio-svc/CLAUDE.md` | Redes: solo `net-bio`. τ configurable, calibrado con LFW en FMR 1/10 000 (ADR-0013). |
| `CLAUDE.md`, `docs/runbooks/**`, `docs/arquitectura/repositorio-y-cicd.md` | Sin S3/AWS en «pendientes»; el VPS es «entorno de demostración (extra)». |
| `README.md` | Objetivo, mapa, arranque local, dónde está la documentación, nota del VPS. |

## Orden

El PR de ADR y delta (tarea 1) va primero. Los demás dependen de él. El PR de diagramas (tarea 2) añade el delta de `PLT-011`. `scripts/ci_compose.py` se reparte en dos PR: 5a (`PLT-004`) y 5b (`PLT-011`, modo `--dev`). El archivo del cambio (tarea 7) va tras 2 y 5a: aplica `PLT-004` modificado y `PLT-011` nuevo a `openspec/specs/plataforma/spec.md`. 5b va tras 7, de modo que su prueba cita `[PLT-011]` cuando ya existe en `openspec/specs/`. Entre 7 y 5b, `PLT-011` figura SIN TEST en la trazabilidad; al ser de nivel `servicio` no la rompe, salvo con `--estricto` (PR `develop → main`), por lo que 5b se fusiona antes de ese PR.

## Riesgos

| Riesgo | Mitigación |
|---|---|
| `scripts/trazabilidad.py` falla si una prueba cita un ID que no está en `openspec/specs/` | Resuelto por el orden: la tarea 7 aplica `PLT-011` a `openspec/specs/` antes de 5b, así que la prueba de 5b cita un ID ya existente |
| `PLT-011` SIN TEST entre 7 y 5b hace fallar `trazabilidad.py --estricto` | 5b se fusiona en `develop` antes del siguiente PR `develop → main` |
| Confundir la excepción de desarrollo con una relajación de R5 | `PLT-011` solo admite `*-db` en `127.0.0.1` y solo con `docker-compose.dev.yml`; base, ci y prod siguen bajo `PLT-001` |

## Verificación

- `grep -rniE 'aws|rekognition|face liveness' docs/ CLAUDE.md infra/ openspec/specs services/*/CLAUDE.md` solo en ADR-0013.
- `grep -rniE 'plan b' docs/ CLAUDE.md infra/ openspec/specs services/*/CLAUDE.md` solo en ADR-0011 y ADR-0013. Se excluye `openspec/changes/` porque la propuesta de este cambio menciona «plan B».
- `grep -rniE 'go/no-go|pendiente S3|pendiente D9' docs/arquitectura` vacío.
- `python3 scripts/trazabilidad.py` y `bash scripts/verificar_repo.sh` en verde.
