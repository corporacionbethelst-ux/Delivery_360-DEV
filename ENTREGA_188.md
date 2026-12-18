# Entrega 188 — diagnóstico local de disponibilidad y capacidad

La 187 quedó verificada antes de aplicar esta entrega: main `90d3b48`, CI50203069346 con sus 17 jobs aprobados, digests publicados, inventarios AMD64/ARM64 de 73 paquetes coincidentes con el lock auditado y ambas exportaciones GHA completadas. El borrador se preparó fuera del checkout mientras finalizaba esa verificación.

El nuevo comando `scripts/operational_snapshot.py` reúne liveness, readiness,
nueve métricas de contraseñas y once de ciclo de vida Redis. Cada observación usa
solo tres GET de loopback con límites de tiempo y tamaño, sin autorización,
proxies, redirecciones, reintentos ni escrituras de negocio. Valida por separado
los status HTTP, JSON de salud y protocolos Prometheus antes de emitir un informe
acotado. Rechaza claves JSON duplicadas, dependencias contradictorias y respuestas
incompletas. Los fallos no reflejan destinos, cuerpos ni mensajes privados.

El informe separa caída de PostgreSQL/Redis, ocupación instantánea de reservas,
retiro de propietarios y fallo de cierre sync. No convierte presencia de cliente
en conectividad, ocupación en saturación sostenida, ejecución CPU en éxito de
negocio ni el retiro async en un fallo de cierre que su adaptador no distingue.
Las tres lecturas no son atómicas y solo observan el proceso API consultado.

Treinta y un contratos nuevos verifican clasificación, estados ambiguos, privacidad,
transporte HTTP real, proxies, redirecciones, errores, timeouts, límites y ausencia
de reintentos. CI añade 16 informes sobre ambas imágenes backend y sus API reales,
con 48 GET en disponibilidad, caída y recuperación. La opción explícita del ensayo
acepta únicamente la caída Redis esperada sin llamar saludable a su informe 503.

Se conservan todos los módulos backend, frontend, dependencias, esquema, cuotas,
Lua, flags y pruebas anteriores. La suite exige 4.718 backend y dos omisiones
previstas de SDK, 591 controles tempranos, 4.384 frontend en 192 suites y 328
herramientas. Continúan los 28 escenarios funcionales, las comprobaciones de
recuperación y los ensayos con 50 cuentas distintas.

No se despliega la aplicación ni se configura monitoreo externo. Continúan
infraestructura, SLO, umbrales y aceptación real; rendimiento 2/4 y avance global
22/35. Procedimiento e interpretación en DIAGNOSTICO_OPERATIVO_LOCAL.md.
