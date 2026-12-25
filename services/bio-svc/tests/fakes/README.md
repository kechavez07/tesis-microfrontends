# tests/fakes

Dobles que solo existen en la etapa `runtime-ci` del `Dockerfile` (pruebas de aceptación del CI).
El contenido de esta carpeta se copia a `app/fakes` únicamente allí.

- La imagen `runtime`, la de producción (se carga a mano; `bio-svc` no se publica en ningún registro), no contiene `app/fakes`: el build falla si aparece.
- El código de producción no tiene ningún «modo prueba»; `runtime-ci` arranca `app.fakes.comparador_prueba:build_app`, que inyecta los dobles en `app.main.build_app`.
- `comparador_prueba.py`: los controles aprueban y el embedding sale de los píxeles. Fotogramas idénticos coinciden y los distintos no. Retos, tokens, cifrado y base de datos son los reales.
- Nunca imágenes ni embeddings reales: solo datos sintéticos.
