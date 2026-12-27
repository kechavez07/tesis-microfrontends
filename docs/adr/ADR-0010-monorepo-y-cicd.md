# ADR-0010 — Monorepo con contrato de Makefile, CI por unidad afectada y CD por SHA

- Estado: aceptado
- Modificada por: ADR-0014 (el VPS con CD desde `main` es un extra fuera de la tesis)
- Fecha: 2026-11-29
- Nota: Se mantiene Node 22 LTS; la major 26 se ignora en Dependabot hasta que sea LTS activa.

## Contexto
Plataforma con 5 microfrontends y 6 servicios en 5 lenguajes, un solo autor, despliegue en un VPS con Docker Compose.

## Decisión
1. Monorepo `apps/` (navegador) + `services/` (servidor) + `packages/` + `contracts/` + `infra/`.
2. Selección de lo afectado con `dorny/paths-filter`; pruebas dentro de la etapa `test` del Dockerfile con un Makefile común.
3. CD: build en CI, push a GHCR con etiqueta SHA, re-etiquetado de lo no cambiado desde el último despliegue bueno (etiqueta git `produccion`) y despliegue por SSH con forced command.
5. Protección de ramas solo con rulesets versionados: `develop` squash + rama al día; `main` merge commit sin "rama al día".
4. Migraciones hacia adelante, expand/contract, ejecutadas por contenedores `*-migrate` antes del `up`.

## Alternativas descartadas
- Nx/Turborepo: no cubren Maven, Composer ni pip sin plugins de terceros.
- Repo por servicio: multiplica la configuración de CI, los hooks y los contratos para un solo autor.
- Compilar en el VPS: no es reproducible, consume la CPU que usa `bio-svc` y no permite rollback por imagen.
- Solo `latest`: impide el rollback.

## Consecuencias
Un SHA identifica el sistema completo. El rollback no revierte el esquema, lo que obliga a migraciones compatibles hacia atrás.
