# Entrega 212: aceptación local y pendientes trazables

Después de verificar el CI y la publicación de main211, esta entrega aborda la
preparación de aceptación de operación, frontend y finanzas. El centro nuevo en
`/manager/admin/acceptance` está disponible para Gerente y Superadmin mediante un
acceso propio en el menú. Mantiene los límites de roles de Administración.

Presenta 15 recorridos manuales con acciones, resultados esperados y enlaces a
las pantallas existentes. Se inicia una ronda con revisión declarada, equipo,
navegador y cuenta vigente; ese contexto queda bloqueado hasta retirar el borrador
expresamente. La sesión protege el borrador y su descarga. Los errores usan modal
central; los avisos informativos siguen el sistema global, abajo a la derecha.

El JSON descargable conserva resultados parciales, fallos y bloqueos, con notas
obligatorias en estos últimos. Solo contiene una declaración del operador: no
autentica el binario ni certifica aceptación. Marcar todos los casos conformes
habilita su revisión, sin cambiar 22/35 ni ejecutar órdenes, cobros o devoluciones.
El borrador es efímero; debe descargarse antes de salir o cambiar credenciales.

Un catálogo único enlaza los 15 casos con tres criterios y documenta los 13
pendientes de los nueve frentes. La herramienta offline verifica formato,
revisión esperada externa, identificadores únicos, notas, fechas, límites y
contadores. Produce un resumen privado sin sobrescribir evidencia y mantiene
explícitamente pendiente la aprobación del responsable.

La guía ACEPTACION_LOCAL.md explica los recorridos, la revisión y qué evidencia
permitirá cerrar criterios. Las pruebas nuevas incluyen contratos de interfaz,
validación cruzada TypeScript/Python y navegador móvil; el laboratorio usa cuentas
reales para descargar declaraciones incompletas y coteja las tablas protegidas.
No presenta estas pruebas automáticas como aceptación humana.

Se conservan backend, API, servicios, OTP, dependencias y recorridos anteriores.
El CI completo y las evidencias de la revisión final son condición para fusionar.
El avance permanece 63% hasta que se cierre un criterio con evidencia real.
