# Diseño: sin plan B en la nube y tesis evaluada en local

La decisión, sus alternativas y consecuencias están en ADR-0013 y ADR-0014. Este diseño solo fija qué pieza cambia.

## Piezas afectadas

| Pieza | Qué cambia |
|---|---|
| `scripts/ci_compose.py` | `[PLT-004]`: `bio-svc` y `bio-db` solo en `net-bio` (hoy acepta también `net-egress`). Prueba que falle primero con `bio-svc` en `net-egress`. |
| `infra/compose/docker-compose.yml` | Se borra el comentario «+ net-egress solo si se activa plan B (AWS) con ADR» de `bio-svc`. Sin cambio de redes: `bio-svc` ya está solo en `net-bio`. |
| `infra/CLAUDE.md` | Cita la excepción de `docker-compose.dev.yml` fijada en ADR-0014 (punto 5 de su Decisión). |
| `docs/arquitectura/**` | Por ADR-0013: diagramas 00, 01, 03c, 05, 07, 07a, 07b, 10 y 10a sin AWS y sin τ «pendiente»; D9 sin plan B; tabla de pendientes sin τ/PAD ni plan B. Por ADR-0014 y la tarea 2 (no por ADR-0013): quitar «propuesta» de las tecnologías decididas en los diagramas donde aparezca y añadir la nota de que la evaluación es local. |
| `services/bio-svc/CLAUDE.md` | Redes: solo `net-bio`. τ configurable, calibrado con LFW en FMR 1/10 000 (ADR-0013). |
| `CLAUDE.md`, `docs/runbooks/**`, `docs/arquitectura/repositorio-y-cicd.md` | Sin S3/AWS en «pendientes»; el VPS es «entorno de demostración (extra)». |
| `README.md` | Objetivo, mapa, arranque local, dónde está la documentación, nota del VPS. |

## Orden

El PR de ADR y delta (este) va primero. Los demás dependen de él. El PR de `scripts/ci_compose.py` y compose va después de fusionar este.

## Verificación

- `grep -rniE 'aws|rekognition|face liveness' docs/ CLAUDE.md infra/ openspec/specs services/*/CLAUDE.md` solo en ADR-0013.
- `grep -rniE 'plan b' docs/ CLAUDE.md infra/ openspec/specs services/*/CLAUDE.md` solo en ADR-0011 y ADR-0013. Se excluye `openspec/changes/` porque la propuesta de este cambio menciona «plan B».
- `grep -rniE 'go/no-go|pendiente S3|pendiente D9' docs/arquitectura` vacío.
- `python3 scripts/trazabilidad.py` y `bash scripts/verificar_repo.sh` en verde.
