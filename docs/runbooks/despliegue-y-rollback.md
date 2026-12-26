# Runbook — despliegue y rollback

> **El VPS es un extra fuera de la tesis** (ADR-0014): es el entorno de demostración (extra). La tesis se evalúa en un equipo local con Docker Compose; nada de lo que sigue se usa en una medición.

| Situación | Acción |
|---|---|
| Despliegue normal | Fusionar PR `develop → main`. `cd.yml` hace el resto |
| Primer despliegue | Fusionar el primer PR `develop → main`: sin etiqueta `produccion`, `cd` construye todo. Si falta alguna imagen `:main`, Actions → cd → Run workflow → `completo: true` |
| Healthcheck falla | Automático: `deploy.sh` vuelve al release en ejecución. Revisar el log del job |
| Release desplegado pero con un fallo funcional | Actions → rollback → Run workflow (vuelve a `previous.sha`) y abrir `hotfix/<área>/<issue>-…` desde `main` |
| Ver qué corre | `ssh deploy@vps estado` |
| Restaurar una base | En el VPS: `restore.sh /opt/plataforma/backups/<dir> <db> ~/clave-age.txt` (subir la clave privada solo para esto y borrarla después) |
