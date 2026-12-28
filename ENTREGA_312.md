# Entrega 312: documentos propios, confirmación y recuperación segura

Base conservada: entrega 311, PR #485, main
7495f9ada050ad157af72ac3e11e133b06eecf0a. Su CI exacto 52353907891 está
aprobado. Antes de integrar se cierra por separado su publicación 52367654408.

Mis Documentos ocultaba fallos de lectura como ausencia de archivos, elegía solo
la primera coincidencia por tipo, usaba fechas del navegador y prometía aprobación
en 24 horas sin una fuente configurada. La selección de un archivo lo enviaba
inmediatamente y un fallo permitía repetirlo sin revisar el resultado anterior.

La pantalla ahora usa la frontera privada REPARTIDOR, datos ligados a credenciales
y un lector estricto de identidades, tipos, estados, revisiones y fechas. Conserva
todos los registros de cada tipo y bloquea nuevas subidas para un tipo duplicado,
aprobado o pendiente. Distingue consulta vacía confirmada, carga por confirmar,
archivo no informado y fechas ausentes. Las horas heredadas sin zona se interpretan
como UTC y se muestran en Caracas. Los duplicados no se corrigen automáticamente.

Elegir un archivo solo prepara la confirmación central. El cliente comprueba
PDF/PNG/JPEG, tamaño máximo de 10 MiB y coherencia de extensión/MIME para UX;
el servidor conserva su validación independiente de bytes y todas sus reglas.
Un bloqueo inmediato impide doble envío en la misma página. Antes del POST se
conserva un aviso mínimo por cuenta y pestaña, sin archivo, nombre, contenido,
revisión ni credenciales. Si no puede guardarse, no se inicia la subida.

Un comprobante válido debe identificar documento, tipo, revisión y estado pendiente.
Se distingue recepción de aprobación, estado consultado y habilitación de cuenta.
Al confirmar otro envío se retira la constancia anterior, para que una respuesta
incierta nueva nunca herede el éxito de una operación previa.
Un ACK válido seguido de 403 conserva solo la constancia textual del envío y retira
los registros privados; no ofrece aprobación ni omite la política de sesión pendiente.
Una respuesta incierta conserva el aviso tras recargar y bloquea nuevos envíos.
La recuperación solo consulta GET. Tras una lectura correcta, retirar el aviso
requiere una decisión explícita que no demuestra que el POST fallara ni lo cancela.
Este aviso no es un comprobante del servidor, una cola ni idempotencia distribuida.
El backend mantiene sus bloqueos, revisiones y prohibición de reemplazar documentos
aprobados o pendientes; no se habilitan sesiones restringidas.

Las descargas usan la identidad y revisión mostradas, nunca navegan a file_url
ni incluyen tokens en enlaces. Los errores de esta pantalla se presentan en modal;
se retira la consulta hasta revisarla de nuevo. El componente compartido conserva
su modo anterior para los demás consumidores y permite notificar el fallo a la
página. Rechaza blobs JSON/HTML y conserva PDF/PNG/JPEG y el binario heredado explícito.
Los avisos informativos mantienen la esquina inferior derecha.

La regresión cubre selección sin POST, confirmación, validación de archivos,
comprobantes contradictorios, almacenamiento bloqueado, respuestas tardías,
permisos, duplicados, fechas, descarga y respuesta perdida tras recargar.
El recorrido sintético existente de perfil conserva sus casos y ejecuta además
la prueba documental. El recorrido nativo añade solo lecturas de documentación,
reintento GET aislado y capturas 1440/390/320 antes de sus dos mutaciones previas.
Las reglas y archivos productivos no se modifican. Sin backend, migraciones,
dependencias, locks, cuotas ni cambios de presupuestos. El ensayo acordado de
50 repartidores, 900 segundos, 15 órdenes y 30 tareas SLA conserva p95 global
por endpoint de un segundo. Preparación: 23/35 (66%), doce criterios externos.
