# tests/fakes

Dobles que solo existen en la etapa `runtime-ci` del `Dockerfile` (pruebas de aceptación del CI).
El contenido de esta carpeta se copia a `app/fakes` únicamente allí.

- La imagen `runtime`, la única que publica `cd.yml`, no contiene `app/fakes`: el build falla si aparece.
- El código de producción no tiene ningún «modo prueba»; el comparador falso se elige con `BIO_COMPARADOR`.
- El comparador falso llega con las pruebas de aceptación (#72). Hoy la carpeta no tiene código.
- Nunca imágenes ni embeddings reales: solo datos sintéticos.
