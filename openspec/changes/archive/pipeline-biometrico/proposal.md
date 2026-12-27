# Propuesta: pipeline biométrico (ADR-0017) y claim ausente en TOK-018

- **Issues:** #83, #206
- **ADR:** ADR-0017
- **Decisiones que toca:** D9 (controles y orden en el servidor), D10 y D11 (sin cambios de sentido); R4 para [TOK-018].

## Problema

1. El orden y las herramientas de los controles faciales estaban en `docs/arquitectura/alcance-funcional.md`, pero ADR-0017, ya citado por `primer-ingreso-y-enrolamiento`, no existía.
2. [TOK-018] no decía qué ocurre si el token de supresión llega sin el claim `creadas_antes` (hallazgo de `revisor-seguridad` en el PR #113, añadido a #83 el 7 de diciembre).

## Alcance

1. ADR-0017 y la alineación del paso 19 del diagrama 3 y de los pasos 6–9 del diagrama 7.
2. [TOK-018] modificado sin cambio de ID: un token sin `creadas_antes` responde 401 y no cambia `bio-db`.

## Fuera de alcance

- Escenarios nuevos para los controles 1–4: ya existen, [BIO-030]..[BIO-036] (cambio `controles-captura-facial`).
- Cambiar [BIO-031]. El spike #87 desaconseja el control del celular como rechazo único; ADR-0017 lo deja como punto abierto para la persona.
- Pesos y versiones (#88), calibración de τ (#73), mejoras (#105) y cualquier código.
