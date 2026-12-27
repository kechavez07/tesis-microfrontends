---
paths:
  - "apps/mf-biblioteca/**"
---

# Aprendizajes del rol frontend-angular

Memoria de este rol: solo la cargan las sesiones que trabajan en su zona. Se versiona y se revisa en el PR.
Añade únicamente lo verificado y reutilizable, una línea por aprendizaje:
`- AAAA-MM-DD · #issue · aprendizaje`
- 2026-12-12 · #89 · Con `createApplication` + `createCustomElement` no hay bootstrap de componente raíz: el router no arranca solo, hay que llamar a `router.initialNavigation()`.
- 2026-12-13 · #101 · En apollo-angular, desuscribirse de `query()` no aborta la petición (envuelve una promesa); `watchQuery().valueChanges` sí.
- 2026-12-13 · #101 · `client.clearStore()` se ejecuta en diferido y cancela también peticiones posteriores; para limpiar al cerrar sesión, abortar las propias y usar `cache.reset()`.
