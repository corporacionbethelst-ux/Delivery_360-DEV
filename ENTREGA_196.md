# Entrega 196 — registro de vehículos con resultado verificable

Se reconfirmaron el CI y la publicación de la 194 (main `f04b2b2`,
CI50564340133), además de cerrar la 195 (main `2267d64`, CI50573102153).
Ambos terminaron con 17 trabajos correctos. Sus ZIP de publicación se cotejaron
por SHA256 y revisión; los dos digests coinciden con los constructores reales,
los inventarios publicados AMD64/ARM64 coinciden con el lock base de 73 paquetes
y ambas exportaciones de caché completaron. El PR #437 recoge el cierre de la 195.

El formulario «Nuevo vehículo» conservaba el borrador después de un error de
transporte y permitía volver a enviarlo. También aceptaba cualquier respuesta
resuelta como éxito y programaba una redirección automática. La entrega reserva
el envío antes de esperar a React, congela los campos y confirma identidad,
revisión, estado inicial y todos los valores enviados antes de mostrar éxito.
La vuelta al catálogo pasa a ser una acción explícita.

Una respuesta incompleta o contradictoria, un fallo de red o un rechazo no
reconocido mantiene bloqueado el borrador. Cerrar y volver a abrir el modal
conserva esa barrera. La pantalla explica la revisión manual por placa y permite
ir al catálogo; no busca automáticamente, reenvía ni atribuye un registro
encontrado a esta solicitud. Salir o recargar descarta el borrador y su bloqueo.
No se añade comprobante persistente ni idempotencia distribuida.

Solo los rechazos conocidos 400/422 y el conflicto de placa tipado permiten
corregir y volver a enviar. Un 409 desconocido conserva la incertidumbre.
Los rechazos 401/403 retiran los datos. El aislamiento por cuenta, rol,
credenciales y desmontaje descarta respuestas tardías. Gerente/Superadmin
mantienen el acceso permitido por el backend; los otros roles no abren el formulario.

La placa se normaliza al introducirla, de modo que el modal conserva exactamente
la placa enviada para su búsqueda manual. La validación local comprueba
placa normalizada, tipos conocidos, modelo y
color obligatorios y sus límites, año entero y fecha calendárica válida. Notas
literales y fechas conservan sus valores; campos opcionales vacíos se omiten,
conforme al contrato de creación anterior. Los errores se muestran en modal
central, con textos fijos para respuestas remotas. El aviso de éxito conserva
el canal informativo existente. Se mantienen estructura y secciones coloridas.

54 contratos nuevos cubren datos, respuestas, envíos simultáneos, permisos,
sesiones, rechazo y bloqueo. Diez escenarios Chromium con API sintética en
320/390 px comprueban diez POST, ninguna consulta automática de negocio y doce
capturas. El recorrido anterior de flota conserva sus quince casos: adapta la
validación de alta al modal local en lugar de su anterior alerta duplicada.
CI conserva todos los comandos anteriores y añade únicamente el nuevo ensayo.

Backend, API, migraciones, dependencias, finanzas y OTP permanecen intactos.
No se despliega en producción ni se certifica capacidad final. Siguen aceptación
de usuarios, infraestructura, proveedores y SLO/RPO/RTO; no aumenta el porcentaje
de criterios cerrados por sumar pruebas de una misma función.

Ver VEHICULOS_REGISTRO_VERIFICABLE.md.
