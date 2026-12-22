---
paths:
  - "apps/shell/**"
  - "apps/mf-sso/**"
  - "apps/mf-academico/**"
  - "apps/mf-admin/**"
  - "packages/**"
---

# Aprendizajes del rol frontend-react

Memoria de este rol: solo la cargan las sesiones que trabajan en su zona. Se versiona y se revisa en el PR.
Añade únicamente lo verificado y reutilizable, una línea por aprendizaje:
`- AAAA-MM-DD · #issue · aprendizaje`

- 2026-12-10 · #130 · El contexto Docker de cada app es su carpeta (`.github/unidades.json`): importar de `packages/*` rompe la imagen hasta que `infra` amplíe el contexto.
- 2026-12-13 · #180 · El `bff` exige `Content-Type: application/json` en toda petición que cambia estado, también sin cuerpo; sin ella responde 403 (los mocks de `fetch` no lo detectan).
- 2026-12-21 · #102 · En `mf-admin`, sin CSP propia (`proxy.ts` con nonce) la CSP por defecto de `edge-proxy` bloquea los scripts inline de Next; y para salir de `basePath` (`/`, `/sso`) se navega con el navegador, no con `next/navigation`.
- 2026-12-21 · #71 · MediaPipe Tasks Vision acepta SRI sin parches: `<script integrity>` para el cargador, `wasmLoaderPath: ''` y `self.Module.wasmBinary` con los bytes pedidos con `integrity`. En Vitest la URL base es `/`, no el `base` de Vite.
- 2026-12-21 · #100 · Apollo 4: `clearStore()` borra la caché de forma asíncrona y la sesión siguiente aún la lee; con `session:ended` crea un cliente nuevo.
- 2026-12-21 · #100 · Un paquete `file:` con `peerDependencies` necesita `preserveSymlinks` (Vite y TypeScript); en un shadowRoot `user.clear()` falla: usa `fireEvent.change`.
