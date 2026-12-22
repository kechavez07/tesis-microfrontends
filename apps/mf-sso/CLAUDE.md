# mf-sso — login, TOTP, consentimiento y captura facial

**Stack:** React + TypeScript + MediaPipe Tasks Vision (WASM y modelos servidos localmente, versión fijada, SRI).
**Subagente:** `frontend-react`. **Contratos:** `contracts/shell-api.md`, `contracts/openapi/bff-auth.yaml`.

## Responsabilidad
Formularios de contraseña y TOTP; texto de consentimiento LOPDP versionado; captura de 8–15 fotogramas JPEG durante el reto y envío `multipart/form-data` a `/bff/auth/face/verify` o `/enroll`.

## Reglas locales
- MediaPipe solo da retroalimentación visual (encuadre, gesto). **El cliente nunca decide** si hubo vida o coincidencia ni cuenta parpadeos para autorizar.
- Los fotogramas viven en memoria; se liberan tras el envío. Nunca `localStorage`, IndexedDB, descargas ni `console.log` de imágenes.
- El `nonce` y `challenge_id` se usan tal como llegan y se descartan.
- Mensajes de error genéricos: no distinguir "usuario no existe" de "contraseña incorrecta", ni qué control biométrico falló.
- Consentimiento antes de abrir la cámara. El enrolamiento facial es obligatorio (ADR-0016): en `PENDIENTE_ENROLAMIENTO`, las condiciones solo ofrecen «Aceptar» y «Cerrar sesión», sin continuar con TOTP. TOTP es únicamente el respaldo ante fallos del factor facial, no una forma de evitar el registro.
- `getUserMedia` solo en contexto seguro; liberar las pistas de la cámara al salir.

## Comandos
Contrato común (no cambies los nombres de los objetivos: el CI los llama):
`make lint` · `make test-unit` · `make migrate` · `make test-integration` · `make test-contract` · `make ci`.
Verificación igual al CI: `docker build --build-context packages=../../packages --target test -t t . && docker run --rm t make ci`.

Adaptador propio en `src/api.ts` (excepción por ruta de `contracts/shell-api.md`): solo `/bff/auth/*` y `/bff/session`, con `credentials: 'include'`. Tras el TOTP se lee `/bff/session` y solo `ACTIVA` navega a `/`. Las llamadas con sesión usan `authFetch` de `src/session.ts` (CSRF en memoria, 401 → `session:ended`); las de contraseña y TOTP no, porque su 401 es un factor fallido. El primer ingreso (cambio de contraseña, alta de TOTP y condiciones) está implementado (#201), y el rostro (login y registro) desde #71.

## Captura facial
- `src/FaceCapture.tsx` orquesta cámara → reto (se pide al pulsar «Comenzar», caduca en 60 s) → 15 fotogramas (`src/camera.ts`) → `multipart`. Salir del paso antes del envío descarta los fotogramas; durante el envío no se puede salir.
- `src/faceGuide.ts` usa solo `FaceDetector` para el encuadre; el gesto lo indica la instrucción del reto. Si MediaPipe no carga, la captura sigue.
- `mediapipe.lock.json` fija versión y SRI del WASM, su cargador y el modelo. `scripts/mediapipe-assets.mjs` (`predev`/`prebuild`) los deja en `public/mediapipe/<versión>/` (fuera de git); el modelo se descarga solo al compilar. Al subir `@mediapipe/tasks-vision`, actualiza versión y hashes.

Ciclo TDD rápido (local): `npm ci && npm run dev` y luego `npm test -- --run`.

Ruta pública: `/sso/`. El proxy quita el prefijo antes de llegar a nginx, así que compila con base `/sso/` (Vite: `base: '/sso/'`; Angular: `--base-href /sso/`). Healthcheck de nginx en `/healthz`.

## Tests obligatorios
Sin consentimiento no se pide la cámara · el envío es `multipart` y no GraphQL · tras el envío no queda ningún fotograma referenciado · errores uniformes.
