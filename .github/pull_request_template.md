## Qué cambia
<!-- Una o dos frases. -->

Closes #

## Escenarios cubiertos
<!-- IDs de openspec, p. ej. [TOK-003] [TOK-004]. Si no aplica: "Sin escenario: <motivo>" -->

## Evidencia TDD
<!-- Comando de pruebas y resultado: primero en rojo (RED) y después en verde (GREEN). -->

## Lista de comprobación
- [ ] La rama sale de `origin/develop` y solo toca la carpeta de mi rol
- [ ] Pruebas escritas antes del código, con el ID del escenario en el nombre
- [ ] Casos de fallo de seguridad incluidos (aud ajeno, IDOR, nonce reutilizado, etc., si aplica)
- [ ] `python3 scripts/trazabilidad.py` sin errores
- [ ] Sin secretos, imágenes faciales ni tokens en el diff
- [ ] Contrato respetado; si cambió, hay ADR
- [ ] `revisor-seguridad` ejecutado y hallazgos resueltos
