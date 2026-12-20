# Avance del sistema después de la entrega 200

El avance verificable hacia producción conserva **22 de 35 criterios cerrados:
63% completado y 37% pendiente**. Se mantiene la misma escala de las auditorías
anteriores. Las mejoras técnicas y pruebas adicionales refuerzan los criterios
existentes; no sustituyen la aceptación humana ni la infraestructura pendiente.

| Frente | Criterios cerrados | Avance | Pendiente | Qué falta cerrar |
| --- | --- | --- | --- | --- |
| Operación: órdenes, entregas y turnos | 3/4 | 75% | 25% | Aceptación completa por responsables con cuentas reales |
| Frontend | 3/4 | 75% | 25% | Validación en dispositivos y navegadores habituales |
| Finanzas USD/VES, cobros y devoluciones | 3/4 | 75% | 25% | Aceptación administrativa y conciliación de casos reales |
| Seguridad | 3/4 | 75% | 25% | Secretos, TLS y configuración del entorno productivo |
| CI y procedimiento de publicación verificable | 4/4 | 100% | 0% | Procedimiento comprobado; cada nueva publicación se coteja por separado |
| Copias y recuperación | 2/3 | 67% | 33% | Ensayar recuperación en infraestructura definitiva y acordar RPO/RTO |
| Rendimiento y capacidad | 2/4 | 50% | 50% | Carga y SLO aceptados por el negocio; hardware final y ensayo representativo |
| Infraestructura de producción | 1/5 | 20% | 80% | Servidor/dominio, TLS y secretos, staging y monitoreo operativo |
| Proveedores externos que se habiliten | 1/3 | 33% | 67% | Configuración real y homologación completa con evidencia del resultado |

## Mejoras técnicas de la 200

- Corrige una suposición temporal del ensayo Redis: en una ventana móvil, reset puede avanzar al cruzar un segundo. Exige progresión no decreciente y acotada por la duración medida; conserva límites, restantes, rechazos y cero reintentos.
- Añade diagnóstico estructurado privado y un archivo de fallo exclusivo que conserva evidencia anterior. Los errores siguen terminando la prueba con código distinto de cero.
- Revalida cuenta, rol y sesión después del flush de PATCH y después del DELETE y la desasignación dentro de la transacción. Una revocación observada en esas esperas provoca rollback.
- Añade un preflight PostgreSQL de metadatos y bloqueos reales antes de la suite completa, conservando todos los comandos previos de pruebas.
- La comprobación previa de la publicación199 detectó el fallo temporal del ensayo; sus artefactos originales se conservaron. Su cierre real es requisito antes de integrar la200 y se vincula al PR.

Las rutas antiguas conservan compatibilidad; estas garantías aplican a operaciones condicionales de clientes actualizados. No añade migraciones ni dependencias. El frontend conserva su estructura y colores. La idempotencia persistente entre sesiones, aceptación humana, infraestructura y homologaciones siguen pendientes. El resultado de publicación de cada nueva integración se verifica por separado.
