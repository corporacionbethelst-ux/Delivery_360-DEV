# Avance de la entrega 300

Preparación productiva: **22/35 criterios (63%)**, **13 pendientes**.
Se acota la lectura documental de GPS y se elimina precarga de archivos en el
búfer de usuario. El resultado de latencia corresponde al CI y sus artefactos;
no se presume el cumplimiento del segundo ni capacidad productiva.

| Frente | Verificados | Avance | Pendiente |
|---|---|---|---|
| Operación | 3/4 | 75% | Aceptación responsable |
| Frontend | 3/4 | 75% | Dispositivos y navegadores habituales |
| Finanzas USD/VES | 3/4 | 75% | Aceptación administrativa y conciliación real |
| Seguridad | 3/4 | 75% | Secretos, TLS y configuración productiva |
| CI y procedimiento de publicación | 4/4 | 100% | Verificar cada nueva publicación por separado |
| Copias y recuperación | 2/3 | 67% | RPO/RTO y hardware definitivo |
| Rendimiento y capacidad | 2/4 | 50% | Estabilidad de un segundo, carga completa y servidor final |
| Infraestructura | 1/5 | 20% | Servidor, dominio, staging y monitoreo |
| Proveedores habilitados | 1/3 | 33% | Configuración y homologación real |

La publicación 299 quedó verificada con 18 trabajos aprobados. Su medición main
incumplió la referencia (GPS p95 1.200,378 ms); la del PR había cumplido
(968,582 ms). Se conservan ambas y se mantiene pendiente la estabilidad.

Se añade reutilización del pool con el mismo máximo de 30 conexiones. La primera
medición 300 incumplió un segundo (GPS p95 1.295,763 ms) y se conserva. La siguiente
revisión debe informar el nuevo resultado real, sin cerrar R3/R4 por un ensayo.
