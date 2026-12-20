# Entrega 197 — alta de zonas y consultas verificables

La entrega 196 se verificó primero: main `91e0d0d`, CI50632685139 con
17 trabajos correctos. Los ZIP de publicación se cotejaron por SHA256 y revisión;
los digests del manifiesto coinciden con ambos constructores, los inventarios
publicados AMD64/ARM64 coinciden con el lock base de 73 paquetes y las dos
exportaciones de caché completaron. El PR #438 recoge el cierre de publicación.

El alta de zonas reserva el envío inmediatamente y congela los campos antes
de esperar la respuesta. Solo confirma un UUID válido y todos los metadatos
enviados: nombre, código, tiempo, prioridad, actividad y color. No interpreta
una respuesta incompleta ni una consulta posterior como comprobante de creación.
Un fallo de red, acuse contradictorio o rechazo no reconocido bloquea el reenvío,
incluso al cerrar y reabrir el diálogo. La revisión manual del catálogo es
explícita, limitada a las 100 zonas cargadas y no atribuye registros encontrados.

Los rechazos conocidos 400/422 permiten corregir los datos; 401/403 los retiran.
Un 409 desconocido mantiene la incertidumbre. Cambios de cuenta, rol,
credenciales y desmontaje descartan respuestas tardías. Los códigos conservan
espacios interiores admitidos por el backend y se normalizan con recorte y
mayúsculas; el formulario muestra el código efectivamente enviado. Se incorpora
tiempo entero entre 1 y 240 minutos. No se envían tarifas ni factores monetarios.

El éxito permite abrir la ficha, actualizar el catálogo o preparar expresamente
otra zona. Un fallo de actualización conserva la confirmación y no repite el
POST. Los errores privados se muestran en el modal central; el aviso de éxito
usa el canal informativo inferior derecho. Se mantienen la paleta y el diseño
colorido, con cuerpo desplazable y acciones visibles en pantallas estrechas.

El catálogo valida la estructura operativa antes de reemplazar la lista y
conserva la última válida ante respuestas incorrectas. Distingue consulta no
confirmada de lista vacía confirmada. No convierte recuentos desconocidos en
cero ni completa importes monetarios heredados. El Operador conserva el catálogo,
la ficha y las consultas independientes de tarifas y factores; no recibe
controles de alta, edición de metadatos ni eliminación. Gerente y Superadmin
mantienen los permisos que autoriza el backend.

74 contratos nuevos y 14 escenarios Chromium con API sintética en 320/390 px
cubren estos recorridos; estos últimos registran diez POST de prueba, 22 GET
operativos y 16 capturas. Los contratos y quince casos anteriores de flota se
conservan. CI añade únicamente el nuevo ensayo, sin retirar comandos previos.

La edición y eliminación existentes solo reciben el ajuste de permisos; su
recuperación de resultados y el control de concurrencia de metadatos siguen
pendientes. No se añade idempotencia persistente. Backend, API, migraciones,
dependencias, finanzas y OTP permanecen intactos. Siguen aceptación real,
infraestructura, proveedores y SLO/RPO/RTO; las nuevas pruebas no certifican
capacidad productiva ni aumentan por sí solas los criterios globales cerrados.

Ver ZONAS_ALTA_VERIFICABLE.md.
