# Alcance funcional del prototipo (decidido el 3–4 de diciembre de 2026)

Base para que el `arquitecto` escriba las capacidades de dominio y sus escenarios con ID.

## Roles
| Rol | Alcance |
|---|---|
| `estudiante` | Solo sus datos: materias, notas y reservas |
| `docente` | Los estudiantes de su semestre y sus notas; también reserva libros |
| `administrador` | Usuarios, roles y asignación de semestre |

## 1. Login (`mf-sso` en React, `auth-svc` y `bio-svc` en FastAPI; `mf-sso` por ruta)
| Paso | Comportamiento |
|---|---|
| 1 | Usuario + contraseña (Argon2id, errores genéricos) |
| 2 | Segundo factor: rostro o TOTP |
| 3a | Rostro: MediaPipe en el navegador solo guía y avisa; 2 gestos al azar; el servidor (`bio-svc`) decide |
| 3b | TOTP |
| 4 | Cookie de sesión solo tras los dos factores → portal |
| Primer ingreso | Cambio de contraseña → configurar TOTP → **aceptar condiciones (obligatorio)** → **registrar el rostro (obligatorio)** |
| Bloqueos | 5 fallos faciales → 30 s (D11); 5 fallos de contraseña → 15 min |

### Controles de la captura facial (en `bio-svc`, servidor) — sin YOLO (decisión del 4-dic)
Orden de lo más barato a lo más caro: si falla un control, no se ejecutan los siguientes.

| Orden | Control | Herramienta | Resultado |
|---|---|---|---|
| 1 | Exactamente una cara | Detector facial de MediaPipe (más de una cara → rechazo) | Rechazo |
| 2 | Sin celular en la imagen | MediaPipe Object Detector (EfficientDet-Lite, COCO), clase `cell phone` | Rechazo; refuerza el PAD |
| 3 | La cara tiene landmarks (versión 1) | MediaPipe Face Landmarker; no detecta mascarilla ni gafas de sol | Rechazo si no hay landmarks |
| 4 | Gesto activo correcto | MediaPipe Face Landmarker en Python sobre los fotogramas | Rechazo si no coincide con el reto |
| 5 | No es foto ni video (PAD) | Silent-Face | Rechazo si falla |
| 6 | Es la persona registrada | **ArcFace con DeepFace** (`model_name="ArcFace"`, distancia coseno), con el rostro alineado con una plantilla de 112x112 (ojos, nariz y boca de MediaPipe), en RGB y normalizado a `(x − 127,5) / 128` (ADR-0017); aceptar si la distancia ≤ τ | Acepta / rechaza |

MediaPipe **no reconoce identidades**: solo localiza caras, landmarks y objetos. Quien distingue a dos personas (por ejemplo, dos personas con barba) es **ArcFace**.

Motivo de descartar YOLO: la detección de personas se resuelve mejor contando caras, y el celular se detecta con MediaPipe Object Detector (Apache-2.0, CPU, mismo ecosistema). Ultralytics YOLO es AGPL-3.0 y añade una dependencia pesada. Queda como trabajo futuro si hiciera falta un detector entrenado a medida. Las licencias de todos los modelos y pesos se revisan en `licencias-modelos.md` (#61). Imágenes solo en memoria (D10/R8: ninguna imagen facial en disco, logs, repo ni fixtures).

### Reconocimiento facial: versión simple ahora, mejoras al final (decisión del 4-dic)
**Versión 1 (para la demo y la primera entrega):**
- ArcFace con DeepFace, distancia coseno, con el rostro alineado con una plantilla de 112x112 (ojos, nariz y boca de MediaPipe), en RGB y normalizado a `(x − 127,5) / 128`. Sustituye a la entrada por defecto de DeepFace (decisión del 27-dic, #68; ADR-0017).
- Enrolamiento con **una** captura válida (que haya pasado los controles 1–5).
- τ provisional (el valor por defecto de DeepFace para ArcFace + coseno, verificado en la versión fijada) en `BIO_UMBRAL_TAU`. Ese valor corresponde a la entrada por defecto de DeepFace, así que con la nueva solo es provisional hasta calibrarlo (#73).

**Mejoras para la fase final (en este orden):**
1. Calibrar τ con LFW a FMR 1/10 000 (ADR-0013); generar al menos 30 000 pares impostores.
2. Enrolamiento con 3–5 capturas y promedio de los vectores.
3. Filtro de calidad antes de comparar: tamaño mínimo de la cara, nitidez, iluminación y pose frontal.
4. Control de unicidad al registrar (diagrama 07b): marcar si el nuevo usuario se parece demasiado a uno existente.
5. Prueba de «impostores difíciles» (pares parecidos, por ejemplo con barba) para reportar su FMR.
6. Si sobra tiempo: RetinaFace como detector para el recorte final de ArcFace.

Limitación a mencionar en la tesis: un cambio grande de aspecto (afeitarse la barba) puede provocar un falso rechazo; las salidas son TOTP y la revocación con nuevo registro.

Otra limitación a mencionar (decisión del 25-dic, #68): la versión 1 no detecta mascarilla ni gafas de sol. Los landmarks no lo permiten y las heurísticas detectaron 23 de 49 gafas y 11 de 24 mascarillas. Queda como trabajo futuro (ADR-0017).

**Enrolamiento obligatorio (decisión del 3-dic):** se justifica como caso de estudio con participantes voluntarios que firman un consentimiento informado de investigación. La recoge ADR-0016, que modifica D10/R8 y la alternativa TOTP de D9. Se mantienen TOTP como respaldo ante fallos (D11) y la revocación en «Mi cuenta». Mencionarlo en Limitaciones.

## 2. Portal (`shell`)
| Elemento | Comportamiento |
|---|---|
| Encabezado | Nombre, rol, cerrar sesión |
| Menú | Módulos según el rol (manifiesto) |
| Inicio | Tarjetas: Académico, Biblioteca; Administración solo para el admin |
| Mi cuenta | Revocar el consentimiento biométrico (borra la plantilla; se vuelve a registrar en el siguiente ingreso) |
| Sesión | Aviso antes de caducar; logout en todas las pestañas (D4) |

## 3. Académico (Spring Boot + React, `<mf-academico>`)
**Modelo:** dos periodos fijos, **Primer semestre** y **Segundo semestre**, cada uno con sus materias precargadas (semillas). El admin asigna un semestre a cada estudiante y a cada docente. Un docente califica **todas las materias de su semestre**. La relación es dinámica: el docente ve a los estudiantes que en ese momento están en su semestre; si el admin cambia de semestre a un estudiante, cambia de lista.

| Rol | Acción | Tipo |
|---|---|---|
| Estudiante | Mis materias (las de mi semestre) | Consulta |
| Estudiante | Mis calificaciones | Consulta |
| Docente | Los estudiantes de mi semestre y las materias | Consulta |
| Docente | Registrar o editar una nota (0–10) de un estudiante de mi semestre en una materia de mi semestre | Escritura |
| Administrador | Asignar o cambiar el semestre de un estudiante o docente | Escritura |

Demuestra autorización por propiedad (pruebas de IDOR): un estudiante no ve notas ajenas; un docente no califica fuera de su semestre.

**Hueco:** los usuarios viven en `auth-svc` y el semestre en `academico-svc` (D12). Solución propuesta: la pantalla de Admin hace dos llamadas: crear el usuario y, después, asignar el semestre por `/graphql/academico` con rol de administrador.

## 4. Biblioteca (Laravel + Angular, `<mf-biblioteca>`)
Catálogo fijo cargado desde `libros.json` (semillas): `codigo`, `titulo`, `autor`, `anio`, `categoria`, `ejemplares`. 32 libros, 60 ejemplares.

| Rol | Acción | Tipo |
|---|---|---|
| Estudiante, docente | Buscar libros por título o autor; ver ejemplares disponibles | Consulta |
| Estudiante, docente | Reservar un libro disponible | Escritura |
| Estudiante, docente | Ver mis reservas y cancelar una | Consulta / escritura |

Reglas: máximo 3 reservas activas; no se reserva sin ejemplares; solo se cancelan las propias.

## 5. Administración (Next.js + NestJS, por ruta)
| Acción | Demuestra |
|---|---|
| Listar usuarios | Acceso solo para el rol administrador |
| Crear usuario con rol **y semestre** | Alta con contraseña temporal |
| Cambiar el rol o el semestre | Cambio de permisos |
| Desactivar usuario | Revocación inmediata de sus sesiones |

## Datos de semillas
Usuarios de prueba (los 3 roles, en ambos semestres), semestres y materias, notas iniciales y `libros.json`. Primer administrador creado por comando de `auth-svc` con la contraseña desde un Docker secret.
