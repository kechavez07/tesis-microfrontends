---
paths:
  - "services/biblioteca-svc/**"
---

# Aprendizajes del rol php-biblioteca

Memoria de este rol: solo la cargan las sesiones que trabajan en su zona. Se versiona y se revisa en el PR.
Añade únicamente lo verificado y reutilizable, una línea por aprendizaje:
`- AAAA-MM-DD · #issue · aprendizaje`

- 2026-12-12 · #93 · Sin `.env`, `php artisan test` (Collision) marca cada prueba con un aviso falso de `file_get_contents`: se usa `vendor/bin/phpunit`.
- 2026-12-12 · #93 · Laravel y Lighthouse publican rutas por defecto (`/storage/*` con `serve`, `/graphql`): al activar una función, comprueba en `SurfaceTest` qué queda expuesto.
- 2026-12-12 · #93 · `config/lighthouse.php` se fusiona solo por clave de primer nivel: al tocar `security`, declara todas sus claves.
- 2026-12-24 · #347 · El bff llama a `POST /graphql`; las pruebas del servicio no detectan un desajuste de ruta, hay que probar el recorrido por el bff.

