# Propuesta: sin plan B en la nube y tesis evaluada en local

- **Issue:** #32
- **ADR:** `docs/adr/ADR-0013-sin-plan-b-nube-tau-calibrado.md` y `docs/adr/ADR-0014-tesis-evaluada-en-local-vps-extra.md` (aceptados)
- **Decisiones que toca:** D9 (ADR-0013). ADR-0010 solo en el papel del VPS (ADR-0014, nota de cabecera).

## Problema

La documentación presenta como abiertas decisiones que el autor ya cerró: un plan B condicional con AWS Face Liveness, un umbral τ y un PAD «pendientes de S3» con go/no-go, y un VPS tratado como entorno de producción de la tesis. El escenario PLT-004 admite además `net-egress` en `bio-svc` «si hay un ADR del plan B».

## Alcance

1. ADR-0013: la detección de vida es solo local (Silent-Face y reto activo); τ es un parámetro de `bio-svc` calibrado con LFW en FMR 1/10 000; PAD se mide con APCER y BPCER.
2. ADR-0014: la tesis se evalúa en local con Docker Compose; el VPS con CD desde `main` es un extra fuera de la tesis («entorno de demostración (extra)»).
3. PLT-004 deja de admitir `net-egress` en `bio-svc` y `bio-db`.
4. PLT-011 (nuevo) fija la excepción de desarrollo de ADR-0014: `docker-compose.dev.yml` solo publica las bases y solo en `127.0.0.1`.

## Fuera de alcance

- Diagramas afectados por ADR-0013 (00, 01, 03c, 05, 07, 07a, 07b, 10 y 10a) y `arquitectura_diagramas_tesis.md`: PR posterior (tarea 2), que además quita «propuesta» de las tecnologías decididas y añade la nota de evaluación en local por ADR-0014.
- `CLAUDE.md`, runbook, `README.md`, compose, `infra/CLAUDE.md`, `services/bio-svc/CLAUDE.md`: PR posteriores (ver `tasks.md`).
- Los escenarios BIO-004 y BIO-005 no cambian: «similitud ≥ τ» sigue en el flujo de verificación.
- `.claude/` (menciones de S3 en `arquitecto.md` y `biometria.md`): aplazado en #29.
- Renombrar `docker-compose.prod.yml`, el Environment `production` o la etiqueta de imagen.

## Escenarios

**Modificado sin cambio de ID** (delta en `specs/plataforma/spec.md`): `PLT-004`, nivel `servicio`. Se elimina «(más `net-egress` únicamente si hay un ADR del plan B)». Se incluye `PLT-003` sin cambios porque comparte requisito.

**Nuevo** (delta en `specs/plataforma/spec.md`, requisito «Excepción de desarrollo»): `PLT-011`, nivel `servicio`. Con `docker-compose.dev.yml` aplicado sobre el compose base, solo `edge-proxy` y las `*-db` publican puertos, y las `*-db` solo en `127.0.0.1` (ADR-0014, punto 5 de su Decisión). Los compose base, ci y prod siguen bajo `PLT-001`. El último ID de `plataforma` era `PLT-010`; ninguno se reutiliza.

El delta se aplica a `openspec/specs/plataforma/spec.md` al archivar el cambio (tarea 7), tras el PR de diagramas (tarea 2) y el de `PLT-004` en `scripts/ci_compose.py` (tarea 5a). Desde ese momento `PLT-011` queda SIN TEST en la trazabilidad hasta que la tarea 5b (modo `--dev`, posterior al archivo) lo cubra con una prueba que cita `[PLT-011]`.
