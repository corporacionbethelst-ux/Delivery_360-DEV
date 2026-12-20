# Entrega 195 — guardado verificado y recuperación de fichas de vehículos

La integración exige cerrar primero el CI y la publicación de la entrega 194:
main `f04b2b2b7ce839a435d3d1d092c41cc8eb139123`, CI50564340133. La preparación
se realiza en una rama aislada mientras concluye esa publicación; no autoriza
omitir sus controles ni integrar con una publicación anterior pendiente.

La ficha conserva su estructura, secciones coloridas, campos y revisión CAS.
Incorpora aislamiento por cuenta, rol, credenciales y vehículo solicitado.
Únicamente Gerente/Superadmin pueden abrir el editor, conforme a los permisos
existentes de escritura. Se descartan lecturas y guardados tardíos tras navegar,
cambiar credenciales o desmontar la página.

Una reserva inmediata impide dos PATCH en el mismo ciclo, antes de que React
actualice los botones. El borrador queda bloqueado durante el envío. Un acuse
solo confirma éxito si contiene el vehículo, revisión válida y los datos enviados,
con la normalización existente de placa, modelo y color. Se conservan los nulos
explícitos al limpiar notas o seguro. No hay redirección diferida: la navegación
posterior es explícita.

Un fallo de transporte o acuse inválido conserva el borrador bloqueado y abre
un modal central. Consultar la ficha reemplaza deliberadamente el borrador por
los datos leídos y permite preparar una nueva edición con su revisión actual;
no repite PATCH ni atribuye una modificación observada al envío anterior.
Una consulta fallida no restaura una instantánea editable antigua. Un rechazo
401/403 retira los datos del editor. Los rechazos conocidos de placa o validación
permiten corregir el borrador; los conflictos de revisión requieren consulta.
Los errores usan mensajes fijos, sin diagnósticos remotos. El éxito usa el aviso
informativo existente. Los modales mantienen acciones visibles en móvil.

La clasificación del vencimiento del seguro usa el calendario de Caracas,
independientemente de la zona horaria del dispositivo. No cambia la fecha
almacenada, la validez documental ni la elegibilidad del repartidor.

48 pruebas nuevas cubren lectores, acuses, nulabilidad, fechas, envío único,
permisos, credenciales, conflictos y recuperación. Las pruebas anteriores de
inventario y editores conservan sus aserciones de comportamiento: sus fixtures
incluyen la sesión autorizada y reconocen el nuevo mensaje fijo/modal de error.
El CI conserva todos los recorridos anteriores y añade ocho escenarios Chromium
320/390 con API sintética: ocho PATCH condicionales, diez GET puntuales y doce
capturas actuales, sin datos de negocio reales.

Backend, API, migraciones, dependencias, finanzas y OTP permanecen intactos.
No se añade comprobante de edición, idempotencia distribuida o persistencia del
bloqueo entre pestañas/recargas. Una nueva visita comienza con una lectura fresca.
Siguen aceptación del negocio, infraestructura, proveedores y SLO/RPO/RTO;
no se certifica capacidad productiva ni se declara cierre al 100%.

Ver VEHICULOS_EDICION_RECUPERACION.md.
