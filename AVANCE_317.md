# Avance de la entrega 317

Se incorpora recuperación explícita de cancelaciones inciertas en el catálogo,
recordatorios mínimos por cuenta y pestaña, bloqueo de comandos sobre la orden,
retiro tras consulta y confirmación, y acceso operativo según el rol. Se
preservan los contratos financieros y la estructura de la interfaz.

| Frente | Verificado | Avance | Pendiente |
|---|---:|---:|---:|
| Operación | 3/4 | 75% | 25% |
| Frontend | 3/4 | 75% | 25% |
| Finanzas USD/VES | 3/4 | 75% | 25% |
| Seguridad | 3/4 | 75% | 25% |
| CI y publicación verificable | 4/4 | 100% | 0% |
| Copias y recuperación | 2/3 | 67% | 33% |
| Rendimiento y capacidad | 3/4 | 75% | 25% |
| Infraestructura productiva | 1/5 | 20% | 80% |
| Proveedores habilitados | 1/3 | 33% | 67% |

**Total: 23/35 (66%); doce criterios pendientes.** Tres aceptaciones de
responsables, siete criterios del entorno definitivo y dos de proveedores.
La verificación de CI y de imágenes no equivale a un despliegue productivo.
El ensayo mantiene 50 repartidores, 900 segundos y 15 órdenes con workers;
un p95 global aprobado no garantiza cada intervalo ni el futuro servidor.

Esta entrega no escribe sobre el checkout local ni sus respaldos mientras
Cloud permanece indisponible. Su disponibilidad, verificación y sincronización
se registran expresamente como pendientes cuando no pueden comprobarse.
