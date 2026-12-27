# ADR-0017: Pipeline biométrico con controles de MediaPipe, Silent-Face y ArcFace

- **Estado:** aceptado
- **Fecha:** 2026-12-23; aceptado el 2026-12-25; entrada de ArcFace cambiada el 2026-12-27
- **Decisiones afectadas:** D9 (decisión en el servidor: concreta los controles y su orden), D10 (imágenes solo en memoria, sin cambios), D11 (un control fallido cuenta como fallo facial, sin cambios)
- **Diagramas afectados:** 3 (paso 19), 7 y 07a (pasos 6–9)
- **Issues:** #83, #206, #357, #68
- **Relacionados:** ADR-0013 (sin plan B en la nube, τ calibrado), ADR-0021 (τ es distancia coseno), ADR-0024 (respuesta de un control fallido)

## Contexto

D9 fija que el servidor decide el segundo factor con PAD, reto activo y ArcFace, pero no dice qué herramienta hace cada comprobación ni en qué orden. `docs/arquitectura/alcance-funcional.md` lo acordó el 4 de diciembre, y [BIO-030]..[BIO-036] ya especifican el comportamiento. Faltaba este ADR, que `openspec/changes/archive/primer-ingreso-y-enrolamiento/proposal.md` ya citaba.

Desde entonces hay dos fuentes nuevas: las licencias (`docs/arquitectura/licencias-modelos.md`) y el [informe del spike #87](https://github.com/kechavez07/tesis-microfrontends/issues/87#issuecomment-7569916063) sobre MediaPipe en Python.

## Decisión

`bio-svc` ejecuta seis controles en este orden, de menor a mayor coste previsto, y se detiene en el primer fallo:

| # | Control | Herramienta | Identificador | Escenario |
|---|---|---|---|---|
| 1 | Exactamente una cara | MediaPipe Face Detector | `single_face` | [BIO-030] |
| 2 | Sin celular (`cell phone`) | MediaPipe Object Detector, EfficientDet-Lite0 (COCO) | `no_phone` | [BIO-031] |
| 3 | La cara tiene landmarks. En la versión 1 no detecta mascarilla ni gafas de sol | MediaPipe Face Landmarker | `no_occlusion` | [BIO-032] |
| 4 | Gesto del reto | MediaPipe Face Landmarker en Python | `gesture` | [BIO-033] |
| 5 | PAD pasivo | Silent-Face, con la media de los fotogramas de la captura | `liveness` | [BIO-005], [BIO-035] |
| 6 | Es la persona registrada | ArcFace con DeepFace: `model_name="ArcFace"`, distancia coseno. Entrada: rostro alineado con una plantilla de 112x112 (ojos, nariz y boca de MediaPipe), en RGB y normalizado a `(x − 127,5) / 128` | — | [BIO-004], [BIO-035] |

1. **Aceptación.** `match` exige superar los controles 1–5 y `distancia ≤ τ` (ADR-0021).
2. **MediaPipe no reconoce identidades.** Localiza caras, landmarks y objetos; solo ArcFace distingue personas. En el navegador, MediaPipe solo guía (R7).
3. **Fallo cerrado.** Un control que no puede evaluarse no se supera. Si hay cara pero el Landmarker no devuelve landmarks, falla el control 3.
4. **Respuesta.** El navegador recibe un mensaje genérico, sin saber qué control falló (R14, ADR-0024). El identificador solo va al log interno, sin datos biométricos (R11).
5. **Umbrales.** Los de los controles 1–5 son configuración de `bio-svc`, no constantes de este ADR. Los fija y justifica `biometria` (#68, #88).
6. **Modelos.** Pesos locales, verificados por hash y sin descargas en ejecución (R15).

### Versión 1 y mejoras

**Versión 1 (demo).** El enrolamiento usa una captura válida, es decir, que supere los controles 1–5. τ es provisional: el valor por defecto de DeepFace para ArcFace con coseno, en `BIO_UMBRAL_TAU`. En DeepFace 0.0.99 es 0,68 (`deepface/config/threshold.py`). Ese valor corresponde a la entrada por defecto de DeepFace, no a la del control 6: se usa solo de forma provisional hasta que #73 lo calibre.

**Mejoras, en este orden** (#73 la primera; #105 las demás):

1. Calibrar τ con LFW a FMR 1/10 000, con al menos 30 000 pares impostores.
2. Enrolar con 3–5 capturas y promediar los vectores.
3. Filtrar por calidad: tamaño de la cara, nitidez, iluminación y pose.
4. Comprobar la unicidad 1:N al registrar ([BIO-014]).
5. Medir el FMR con impostores difíciles.
6. Si sobra tiempo, usar RetinaFace para el recorte, tras revisar su licencia.

La detección de mascarilla y gafas de sol queda como trabajo futuro, fuera de esta lista (ver «Decisión sobre el control 3»).

## Evidencia del spike #87

Medido con `mediapipe` 1.3.0, Python 3.12 y 2 CPU, sobre 2 a 11 fotos por clase. Son cifras orientativas.

| Señal | Resultado | Lectura |
|---|---|---|
| Face Detector | 2,6 ms por fotograma | Viable |
| Face Landmarker | 12 ms por fotograma con cara; sin landmarks en 4 fotos donde el detector sí ve una cara | Viable; falta medir la frecuencia en secuencias |
| Giro | 6 de 10 fotos con cara superan 35° de yaw; sin etiquetas de dirección | Medir el **cambio** de yaw respecto al fotograma frontal inicial; punto de partida, 20° |
| Parpadeo | 5 de 6 con umbral 0,4 y 3 de 6 con 0,5, en fotos sueltas | Falta medir la secuencia abierto–cerrado–abierto |
| `cell phone` | Con umbral 0,30 detecta 7 de 10 móviles; con 0,60, 5 de 10. Un falso positivo verificado, con 0,58 | **No apto como control único** |
| EfficientDet-Lite0 | 38 ms por fotograma, cerca del 72 % del coste de MediaPipe | El control 2 cuesta más que el 3 y el 4 |

El spike da el visto bueno a los controles 1 y 4. No probó la oclusión (control 3), Silent-Face ni ArcFace.

## Evidencia de la viabilidad de #68

- **τ por defecto:** DeepFace 0.0.99 usa 0,68 para ArcFace con distancia coseno y su propia entrada.
- **Alineación:** alinear solo con los ojos de MediaPipe reproduce el resultado de DeepFace, pero esa entrada separa mal fotos distintas. Se sustituye por la plantilla de 112x112 (ver «Decisión sobre la entrada de ArcFace»).
- **PAD:** la decisión usa la media de los fotogramas de la captura, no cada fotograma por separado.
- **Mascarilla y gafas de sol:** los landmarks no permiten detectarlas, y las heurísticas probadas detectaron 23 de 49 gafas y 11 de 24 mascarillas.
- **Imagen:** `bio-svc` añade TensorFlow y PyTorch para CPU.

## Decisión sobre el control 2

**Se mantiene el rechazo de la captura cuando se detecta un celular; [BIO-031] no cambia.** Los falsos rechazos se miden en la evaluación y se declaran en los resultados. Lo decidió la persona el 2026-12-25 ([comentario en #68](https://github.com/kechavez07/tesis-microfrontends/issues/68#issuecomment-8073057756)).

El spike recomendaba usar `cell phone` como señal auxiliar o no usarlo, mientras que el alcance y [BIO-031] lo exigen como rechazo. Opciones valoradas:

| Opción | A favor | En contra |
|---|---|---|
| **Mantener el rechazo (elegida)** | Sin cambios en la spec ni en `check_capture` | Un falso positivo rechaza a un usuario legítimo y suma para el bloqueo de D11 |
| Señal auxiliar, solo en el log | Sin falsos rechazos por este control | Exige modificar [BIO-031] y [BIO-035]; mantiene los 38 ms |
| Retirarlo | Quita unos 38 ms por fotograma y un modelo | Exige retirar [BIO-031]; la suplantación con pantalla depende del reto y del PAD |

En cualquier caso, el control 2 **no cuenta como detección de vida**: la defensa frente a fotos y pantallas es el reto más Silent-Face, medido con APCER y BPCER.

## Decisión sobre el control 3

**En la versión 1, el control 3 solo exige landmarks de la cara ([BIO-032]).** La detección de mascarilla y gafas de sol queda como limitación declarada y trabajo futuro: los landmarks no la permiten y las heurísticas fallan en más de la mitad de los casos. Lo decidió la persona el 2026-12-25 ([comentario en #68](https://github.com/kechavez07/tesis-microfrontends/issues/68#issuecomment-8073872951)).

El identificador `no_occlusion` y su `motivo` no cambian, para no romper el log ni el contrato. Superar este control no significa que la cara esté descubierta.

## Decisión sobre la entrada de ArcFace

**El rostro se alinea con una plantilla de 112x112, usando los ojos, la nariz y la boca que localiza MediaPipe, y entra en RGB normalizado a `(x − 127,5) / 128`.** Lo decidió la persona el 2026-12-27, con las medidas de [#376](https://github.com/kechavez07/tesis-microfrontends/pull/376).

**Entrada anterior, descartada:** la caja de la cara nivelada solo con los ojos, en BGR y con valores de 0 a 1. Es la entrada por defecto de DeepFace 0.0.99. Se descartó porque deja demasiado cerca fotos distintas: casi una de cada diez parejas queda en 0,68 o menos.

Medido en 190 fotos públicas que superan los controles 1, 3 y 5 (17 955 pares de fotos distintas), con las mismas fotos y los mismos pares para las dos entradas:

| Medida | Entrada anterior | Entrada nueva |
|---|---|---|
| Distancia entre fotos distintas, p1 | 0,102 | 0,651 |
| Distancia entre fotos distintas, p5 | 0,438 | 0,773 |
| Distancia entre fotos distintas, mediana | 0,915 | 0,951 |
| Pares distintos con distancia ≤ 0,68 | 9,99 % | 1,40 % |
| Pares distintos por debajo del p95 de una foto frente a su versión girada 15° | 2,85 % | 0,006 % |

La última fila no depende de la escala de las distancias, que cambia con la entrada. #376 también midió por separado el recorte, el orden de canales y la normalización: los tres mejoran la separación, y el recorte es el que más aporta.

**Qué no mide.** No hay varias fotos de una misma persona, así que estas cifras no dan falsos rechazos ni una FMR con identidades, y no sirven para fijar τ. Girar una foto es una referencia débil de «misma persona».

**Efecto en las plantillas.** Los embeddings de las dos entradas no son comparables aunque los pesos sean los mismos. Por eso cambia `version_modelo`, y las plantillas anteriores no se comparan: exigen volver a registrarse ([BIO-017]).

## Alternativas consideradas

| Alternativa | Por qué no |
|---|---|
| YOLO (Ultralytics) para personas y celular | Licencia AGPL-3.0 y dependencia pesada; MediaPipe cubre ambas cosas con Apache-2.0 |
| Decidir el gesto o la vida en el navegador | El cliente es manipulable (R7; hallazgo #4 de LoginSWS) |
| Servicio de liveness en la nube | Descartado en ADR-0013 |
| Ejecutar todos los controles y combinar puntuaciones | Más coste por petición y una regla más difícil de explicar y probar |
| Mantener la entrada por defecto de DeepFace en ArcFace | Separa peor las fotos distintas (ver «Decisión sobre la entrada de ArcFace») |
| PAD antes que el gesto (orden anterior del diagrama 3) | El alcance ordena primero el gesto, que reutiliza los landmarks del control 3 |

## Consecuencias

- **Contratos:** sin cambios de esquema. Las descripciones de `auth-bio.yaml` y `auth-svc.yaml` ya recogen el control 3 de la versión 1.
- **Escenarios:** ninguno nuevo. [BIO-030]..[BIO-036] cubren los controles 1–4; [BIO-032] se modifica en `openspec/changes/archive/ajustes-version-1/`. [BIO-002], [BIO-004] y [BIO-005] se revisaron y son coherentes con este ADR. La nueva entrada de ArcFace no modifica ninguno: [BIO-017] ya cubre el cambio de `version_modelo`.
- **Código:** `services/bio-svc/app/pipeline.py` aplica el orden con controles inyectados, y los pesos están fijados por SHA-256 en `services/bio-svc/models/manifest.sha256` (#88). Los adaptadores de #68 llegan en dos PR:
  - [#365](https://github.com/kechavez07/tesis-microfrontends/pull/365), fusionado: controles 1 a 4 con MediaPipe, sin conectar a `build_app`.
  - [#376](https://github.com/kechavez07/tesis-microfrontends/pull/376), abierto: Silent-Face con la media de los fotogramas, ArcFace y la carga de los modelos al arrancar. Se midió con la entrada anterior; antes de fusionarse debe aplicar la nueva y cambiar `version_modelo`.
- **Plantillas:** las creadas con la entrada anterior exigen volver a registrarse.
- **τ:** 0,68 sigue en `BIO_UMBRAL_TAU` solo como valor provisional. #73 lo calibra con la entrada nueva.
- **Imagen de `bio-svc`:** se acepta `mediapipe` 1.3.0 (#365). Se instala con `--no-deps` desde `requirements-nodeps.txt`, sin `opencv-contrib-python`: se usa `opencv-python-headless`. Mantiene `matplotlib`, con `MPLCONFIGDIR=/tmp/matplotlib`, y añade `libegl1` y `libgles2`. #376 añade TensorFlow y PyTorch para CPU, así que la imagen crece.
- **Licencias:** uso no comercial, y la imagen con pesos no se publica en un registro público.
- **Diagramas:** el paso 19 del diagrama 3 y su fuente siguen este orden. En el 7 se corrige el texto; la fuente `candidate-07a.json` aún dibuja «Reto y PAD» antes que «Control de calidad» y se rehace con las mejoras de #105.

### Pendiente de verificar

- Control 2: falsos rechazos, que se declaran en los resultados.
- Control 4: dirección del giro, efecto espejo y parpadeo en vídeo.
- Frecuencia de fotogramas sin landmarks. El spike propone descartarlos con un límite; hacerlo exige cambiar la regla 3 con datos.
- Control 5: APCER y BPCER de Silent-Face.
- Control 6: falsos rechazos y FMR con varias fotos por identidad, con la entrada nueva (#73).
- Tiempo total de una petición de 8–15 fotogramas con los seis controles.

### Riesgos residuales

- Un falso positivo del control 2 rechaza a un usuario legítimo y suma para el bloqueo de D11. Se acepta con la decisión del 2026-12-25; la salida es TOTP.
- Una captura con mascarilla o gafas de sol puede superar el control 3, también al registrar el rostro. En el login decide después ArcFace. Es una limitación declarada de la tesis.
- Un cambio grande de aspecto puede causar un falso rechazo. Las salidas son TOTP y volver a registrarse.
- Con el τ provisional no hay una FMR medida; no debe reportarse como resultado. 0,68 procede de otra entrada y, con la nueva, el 1,40 % de los pares de fotos distintas aún queda en ese valor o menos: hasta calibrar, ArcFace puede aceptar a otra persona.
- La entrada deja de ser la que DeepFace trae por defecto. No se comprobó con qué preprocesado se entrenaron estos pesos; la elección se apoya en las medidas de #376.
- La alineación depende de que MediaPipe localice bien los ojos, la nariz y la boca. No se ha medido su efecto en los falsos rechazos.
- La inyección de vídeo con una cámara virtual sigue siendo un riesgo documentado en el diagrama 5.
