# Licencias de los modelos biométricos y de los conjuntos de datos

- **Issue:** #61
- **Consulta de las fuentes:** 2026-12-23
- **Decisiones y reglas:** ADR-0013, ADR-0017, R8, R15
- **Alcance:** modelos y datos de los controles 1–6 de `docs/arquitectura/alcance-funcional.md`. No fija versiones ni hashes (#88). No es asesoría legal.

## Resumen

| Pieza | Uso | Licencia del código | Licencia de los pesos o datos | Conclusión |
|---|---|---|---|---|
| ArcFace con DeepFace | Control 6 | MIT | Heredada del modelo original; se trata como **solo investigación no comercial** | Permitido en la tesis; no redistribuir |
| Silent-Face | Control 5 (PAD) | Apache-2.0 | El repositorio con los pesos es Apache-2.0; procedencia de los datos de entrenamiento **sin resolver** | Permitido en la tesis; no redistribuir |
| MediaPipe Face Detector | Control 1 y guía en el navegador | Apache-2.0 | Apache-2.0 | Permitido |
| MediaPipe Face Landmarker | Controles 3 y 4 | Apache-2.0 | Apache-2.0, incluido el paquete `.task` | Permitido |
| MediaPipe Object Detector, EfficientDet-Lite0 | Control 2 | Apache-2.0 | Apache-2.0 | Permitido |
| COCO | Entrenó EfficientDet-Lite0; no se descarga | — | Anotaciones CC BY 4.0; imágenes bajo los términos de Flickr | Sin uso directo |
| LFW | Calibrar τ | — | **Sin resolver**: la página oficial no responde | Decide la persona antes de calibrar |
| Ultralytics YOLO | Ninguno | AGPL-3.0 | AGPL-3.0 | **Descartado** |

## Modelos

### ArcFace (DeepFace e InsightFace)

- **DeepFace, código:** MIT ([LICENSE](https://github.com/serengil/deepface/blob/master/LICENSE)).
- **Pesos que descarga DeepFace:** `arcface_weights.*`, de [`serengil/deepface_models`](https://github.com/serengil/deepface_models). El repositorio es MIT, pero su README advierte: «Licence types will be inherited if you are going to use those models».
- **Origen que declara DeepFace:** la [sección de licencias](https://github.com/serengil/deepface#licence) enlaza ArcFace con [`leondgarse/Keras_insightface`](https://github.com/leondgarse/Keras_insightface), con licencia MIT, que es una implementación en Keras de InsightFace.
- **InsightFace:** el código es MIT, pero los modelos no ([README, «License»](https://github.com/deepinsight/insightface#license)): «The training data containing the annotation (and the models trained with these data) are available for non-commercial research purposes only».

Las fuentes consultadas no dicen con qué datos se entrenó `arcface_weights`. Se aplica la lectura más restrictiva: solo investigación no comercial. La tesis cumple esa condición; un uso comercial exigiría otra licencia u otro modelo.

### Silent-Face

- **Código y repositorio:** Apache-2.0, «Copyright 2020 Minivision» ([LICENSE](https://github.com/minivision-ai/Silent-Face-Anti-Spoofing/blob/master/LICENSE)). Los pesos `2.7_80x80_MiniFASNetV2.pth` y `4_0_0_80x80_MiniFASNetV1SE.pth` están en ese mismo repositorio (`resources/anti_spoof_models/`), sin una licencia aparte.
- **Datos de entrenamiento:** no son públicos. Un miembro del proyecto lo atribuye a cuestiones legales y de privacidad ([issue 29](https://github.com/minivision-ai/Silent-Face-Anti-Spoofing/issues/29)).
- **Sin resolver:** los issues [146](https://github.com/minivision-ai/Silent-Face-Anti-Spoofing/issues/146) y [147](https://github.com/minivision-ai/Silent-Face-Anti-Spoofing/issues/147) preguntan si Apache-2.0 cubre los pesos y de dónde salen los datos. A la fecha de consulta no hay respuesta de los autores.
- `resources/detection_model/` (RetinaFace) no se usa: la cara la localiza MediaPipe. No se copia a la imagen.

### MediaPipe

- **Código:** Apache-2.0 ([LICENSE](https://github.com/google-ai-edge/mediapipe/blob/master/LICENSE)). El paquete npm `@mediapipe/tasks-vision` 0.10.35 que usa `mf-sso` declara Apache-2.0.
- **Modelos:** la documentación de Google ([Face Detector](https://developers.google.com/edge/mediapipe/solutions/vision/face_detector), [Face Landmarker](https://developers.google.com/edge/mediapipe/solutions/vision/face_landmarker), [Object Detector](https://developers.google.com/edge/mediapipe/solutions/vision/object_detector)) enlaza las descargas a la organización `litert-community` de Hugging Face. Sus fichas dicen que los archivos son idénticos a los de `storage.googleapis.com/mediapipe-models`.

| Modelo | Texto de la ficha |
|---|---|
| [BlazeFace Short Range](https://huggingface.co/litert-community/MediaPipe-FaceDetector-BlazeFace-Short-Range) | «Stated as Apache License, Version 2.0 in the bundled upstream Google model-card PDF» |
| [Face Landmarker](https://huggingface.co/litert-community/MediaPipe-FaceLandmarker) | «Stated as Apache License, Version 2.0 in the bundled upstream Google model-card PDFs» |
| [EfficientDet-Lite0](https://huggingface.co/litert-community/MediaPipe-ObjectDetector-EfficientDet-Lite0) | «Distributed under Apache License, Version 2.0 alongside the MediaPipe release artifacts» |

**¿Cubre la licencia el paquete `.task`?** Sí, según la ficha: `face_landmarker.task` se publica como `apache-2.0` y reúne tres modelos (BlazeFace, Face Mesh V2 y Blendshape V2), cada uno con su ficha PDF. El mismo archivo sirve para Python y para el navegador. Las citas son de las fichas web; los PDF no se pudieron abrir en esta revisión.

**Uso previsto.** Las fichas de BlazeFace y Face Landmarker excluyen el reconocimiento de identidad: «Any form of surveillance or identity recognition is explicitly out of scope and not enabled by this technology». Aquí MediaPipe solo cuenta caras y mide landmarks; la identidad la decide ArcFace (ADR-0017). La tesis debe declararlo entre sus limitaciones.

## Conjuntos de datos

### COCO

[Términos de uso](https://cocodataset.org/#termsofuse): las anotaciones «are licensed under a Creative Commons Attribution 4.0 License» y «The COCO Consortium does not own the copyright of the images. Use of the images must abide by the Flickr Terms of Use». El proyecto no descarga COCO; solo usa un modelo entrenado con él.

### LFW

- **Página oficial:** `http://vis-www.cs.umass.edu/lfw/`. El 2026-12-23 el dominio no existe en DNS (`NXDOMAIN`), así que no se pudieron leer sus condiciones. La [página de Erik Learned-Miller](https://people.cs.umass.edu/~elm/), coautor, sigue enlazando a esa dirección.
- **Informe técnico** ([PDF](https://people.cs.umass.edu/~elm/papers/lfw.pdf)): dice que las imágenes proceden de «news articles on the web». Una búsqueda automática en su texto no encontró ninguna licencia.
- **Estado: sin resolver.** No se usa la licencia que indique un espejo. Son fotografías de prensa de personas reales, con posibles derechos de terceros.

Antes de ejecutar la calibración (#73), la persona decide si acepta LFW con esta reserva y de qué fuente lo obtiene.

## YOLO, descartado

Ultralytics YOLO es [AGPL-3.0](https://github.com/ultralytics/ultralytics/blob/main/LICENSE), con una licencia comercial aparte. La AGPL obliga a ofrecer el código fuente completo a quien use el servicio por red, y YOLO añade una dependencia pesada. MediaPipe cubre las caras y el celular con Apache-2.0. YOLO no se usa ni como dependencia ni como peso.

## Consecuencias

1. **Uso no comercial.** La tesis declara que el prototipo es investigación académica no comercial.
2. **La imagen de `bio-svc` no se publica en un registro público.** `.github/workflows/cd.yml` incluye `bio-svc` entre las imágenes que sube a GHCR, y el repositorio es público. Hoy la imagen no lleva pesos (`services/bio-svc/models/manifest.sha256` está vacío) y no consta ninguna ejecución de `cd.yml`. La visibilidad de los paquetes en GHCR no se pudo comprobar. **Antes de fijar pesos (#88), `infra` debe excluir `bio-svc` de la publicación o garantizar que el paquete es privado.**
3. **LFW fuera del repo**, de las imágenes y del CI. Se monta desde fuera en solo lectura.
4. **Pesos locales y verificados.** `bio-svc` los comprueba por SHA-256 al construir. Los del navegador se sirven desde el mismo origen con versión fijada y SRI, sin CDN (R15).
5. **Avisos de Apache-2.0.** `mf-sso` distribuye MediaPipe y BlazeFace al navegador: su imagen debe incluir una copia de la licencia.
6. **Modelos nuevos.** RetinaFace (mejora 6 de ADR-0017) y cualquier otro peso se revisan aquí antes de usarse.

## Pendiente de una persona

- [ ] Aceptar o sustituir LFW.
- [ ] Aceptar los pesos de Silent-Face sin procedencia documentada de sus datos.
- [ ] Encargar a `infra` el punto 2 antes de #88.
