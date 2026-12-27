# Tareas: AUT-006 no registra intento si la petición se rechaza antes de evaluar la credencial

| # | Tarea | Área | Rol | Escenarios | Depende de | Estado |
|---|---|---|---|---|---|---|
| 1 | Delta de AUT-006, 400 y 503 de `POST /password` en `auth-svc.yaml`, aplicar el delta a `openspec/specs/` y archivar el cambio | `openspec/`, `contracts/` | `arquitecto` | AUT-006 | — | Hecho en el PR de la issue #143 |
| 2 | Prueba de la saturación que cite `[AUT-006]` (hoy `test_r14_saturado_responde_503_sin_sesion_ni_intento` no lo cita) | `services/auth-svc` | `auth-python` | AUT-006 | 1 | Pendiente |

El cambio se crea y se archiva en el mismo PR: no tiene código que esperar, y `openspec/README.md` archiva al fusionar.
