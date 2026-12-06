# Entrega 165 — Coordinación de pruebas concurrentes

Las pruebas de revocación durante cancelación, cierre de entrega y asignación
ejecutan sus peticiones mediante HTTP ASGI nativo. La petición y su pausa usan
el mismo bucle asíncrono; PostgreSQL mantiene transacciones y sesiones separadas.
Se retiran de esos casos el salto a un hilo, los Future compartidos entre bucles
y la espera fija de cinco segundos que produjo un fallo intermitente en la 164.

El mecanismo compartido identifica una respuesta prematura con su código HTTP,
conserva las excepciones originales y limita la prueba completa a treinta
segundos. Al salir por error, timeout o cancelación, libera la pausa, cancela
y espera las tareas pendientes antes de que se cierren los recursos de la prueba.
No modifica tiempos de espera de la aplicación ni sustituye bloqueos de base de
datos por simulaciones.

Se conservan las mutaciones concurrentes y las aserciones de los 22 casos:
tres de cancelación, nueve de cierre y diez de elegibilidad de asignación.
Diez contratos adicionales comprueban el mecanismo con HTTP ASGI y tareas
controladas, incluidos errores antes y después de la pausa y la cancelación
del llamador. El CI ejecuta esos contratos y los 22 casos PostgreSQL como
control previo, además de conservarlos en la suite completa.

El ensayo de navegador de entrega con OTP espera que el interceptor haya
registrado la petición retenida antes de comprobar el envío único. Conserva
sus diez comprobaciones: el botón desactivado por sí solo no demuestra que
el navegador ya haya procesado la petición. No añade esperas fijas ni modifica
la interfaz de la aplicación.

No cambia código de aplicación, interfaz, permisos de negocio, rutas, OpenAPI,
importes, esquema de base de datos, paquetes o referencias de acciones del CI.
Las demás pruebas concurrentes conservan sus mecanismos anteriores: esta entrega
no certifica la eliminación de todos los posibles fallos intermitentes.
La aceptación operativa, capacidad representativa, infraestructura y homologación
de proveedores continúan pendientes.
