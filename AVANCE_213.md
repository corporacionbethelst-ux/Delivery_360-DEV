# Avance del sistema después de la entrega 213

El avance verificable conserva **22/35 criterios: 63% completado y 37% pendiente**.
Quedan 13 criterios. El centro de aceptación permite recopilar y revisar evidencia
para cerrar tres de ellos, pero sus resultados declarados no son aprobación.

| Frente | Cerrados | Avance | Pendiente | Evidencia necesaria |
| --- | --- | --- | --- | --- |
| Operación | 3/4 | 75% | 25% | Aceptación responsable de los cinco recorridos operativos |
| Frontend | 3/4 | 75% | 25% | Cinco recorridos en dispositivos y navegadores habituales |
| Finanzas USD/VES | 3/4 | 75% | 25% | Aceptación administrativa y conciliación de los cinco recorridos |
| Seguridad | 3/4 | 75% | 25% | Secretos, TLS y configuración del entorno productivo |
| CI y procedimiento de publicación | 4/4 | 100% | 0% | Procedimiento comprobado; verificar cada nueva publicación por separado |
| Copias y recuperación | 2/3 | 67% | 33% | Recuperación definitiva y RPO/RTO acordados |
| Rendimiento y capacidad | 2/4 | 50% | 50% | R3: carga sostenida y SLO aceptados; R4: servidor final, recursos y margen |
| Infraestructura productiva | 1/5 | 20% | 80% | Servidor/dominio, TLS/secretos, staging y monitoreo operativo |
| Proveedores habilitados | 1/3 | 33% | 67% | Alcance/configuración y homologación real con evidencia |

## Qué cambia en esta entrega

- Centro de aceptación local con 15 recorridos de operación, frontend y finanzas.
- Informes parciales y fallos revisables por revisión/equipo/navegador/cuenta.
- Catálogo único de los 13 pendientes con responsables y evidencia requerida.
- Revisión offline estricta y pruebas cruzadas, sin aprobación automática.
- Guía para convertir las pruebas del usuario en cierres verificables.

Si los tres criterios locales se aceptan con sus responsables y evidencia, la
proyección sería **25/35 (71%)**. No se aplica ese porcentaje por crear el centro,
completar casillas o aprobar pruebas automáticas. Cada criterio cerrado añade
aproximadamente 2,86 puntos. La infraestructura y proveedores requieren su entorno
y acceso reales; los 50 repartidores simultáneos no constituyen por sí solos un
SLA del negocio ni una prueba de capacidad del hardware productivo.

La 213 permite retomar archivos validados sin perder resultados ni cambiar su identidad. No cierra criterios humanos por sí sola.
