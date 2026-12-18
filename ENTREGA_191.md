# Entrega 191 — captura acotada de evidencias de publicación

Se cerró primero la publicación 190: main
`84e96d95b4f01e1f8c347b613cc0956a1da68164`, CI50318151151 con 17 jobs aprobados,
digests, inventarios publicados AMD64/ARM64 de 73 paquetes y ambas exportaciones
de caché verificados independientemente.

El nuevo colector reúne run, historial completo de jobs, metadatos y ZIP desde
endpoints GET de GitHub. Fija host y repositorio, verifica revisión y aprobación,
coteja el ZIP por SHA256 y repite la lectura del run para detectar cambios durante
la captura. Conserva la validación de la 190 y entrega entradas compatibles con
su revisión offline, sin cambiar comandos anteriores.

Cuando la conexión del cliente rechaza una descarga binaria, un flag explícito
permite usar el ZIP original del conector autorizado, con el mismo cotejo por
digest. El resumen distingue metadatos de red y archivo aportado; no hay cambio
silencioso de transporte ni certificación de origen de archivos conservados.

Se acotan respuestas, historial combinado, stdout, stderr, páginas y tiempo por
proceso. La salida exige carpeta nueva, resumen con hashes y validación previa;
los errores omiten campos privados. Un fallo de disco puede dejar un paquete
incompleto, documentado y sin confirmación de éxito. No despliega ni revierte datos.

38 contratos nuevos y dos ejemplos CI prueban captura a revisión, objetos Git,
planes y diez recursos Kubernetes. Los paquetes sintéticos se identifican como
tales y no contactan GitHub. Continúan 4.718 pruebas backend más dos omisiones
previstas de SDK, 591 controles tempranos, 4.384 frontend en 192 suites,
429 herramientas y 28 escenarios funcionales con restauración y 50 cuentas.

Backend, frontend, infraestructura, dependencias, pruebas, comandos y pasos de CI
anteriores permanecen intactos. El colector no firma archivos ni certifica
compatibilidad, registro vivo o caché. Siguen infraestructura, aceptación y
RPO/RTO/SLO; global 22/35 y rendimiento 2/4. Ver CAPTURA_PUBLICACION.md.
