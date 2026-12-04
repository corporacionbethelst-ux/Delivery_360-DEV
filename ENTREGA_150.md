# Entrega 150 — Confirmación de entrega del repartidor con OTP

El botón «Entregado» en `/rider/my-orders/[id]` abre una confirmación central con destinatario, dirección y campo para el código de entrega. El OTP se solicita al destinatario; si no lo recibió, la interfaz indica pedir a un responsable que revise su envío. Esta pantalla no genera ni revela códigos ni afirma haber enviado una notificación. El servidor conserva la decisión sobre cuándo exigir OTP.

El código se transmite únicamente en el cuerpo de la petición existente de cambio de estado, como texto para conservar ceros iniciales. Se limpia al enviar, cancelar o recibir un error. No se incorpora a la URL ni se guarda en el navegador. El modal mantiene controles accesibles en pantallas de 320 y 390 píxeles, bloquea cierres mientras se confirma y evita envíos duplicados. La confirmación queda por encima de los avisos informativos para que estos no oculten sus controles.

Una respuesta incierta no provoca otro cambio de estado: exige consultar por GET y revisar el resultado antes de una nueva confirmación explícita. La respuesta de cierre debe corresponder a la misma entrega y orden; una lectura posterior confirma su estado. Cambios de sesión, credenciales o ruta invalidan acciones anteriores. Los errores aparecen en el modal central y los avisos informativos abajo a la derecha.

El detalle usa los campos canónicos de recogida y destino, conserva la lectura exacta del bono y muestra horas de Venezuela. No inventa horas cuando faltan datos. Las causas de entrega fallida mantienen su recorrido existente.

La cobertura incorpora contratos del cuerpo HTTP, pruebas de interfaz y un recorrido de navegador sobre el build de producción con respuestas simuladas claramente identificadas. El laboratorio con API y PostgreSQL reales verifica rechazos sin OTP y con OTP incorrecto sin alterar movimientos monetarios; después confirma con OTP válido, pierde deliberadamente la respuesta tras el commit y recupera el estado por GET sin repetir la escritura. Conserva los cuatro cierres y los totales monetarios previos del recorrido.

No hay cambios de backend, API pública, dependencias, migraciones ni reglas monetarias. La publicación exige CI completo de la fuente final y revisión de sus artefactos. Esta entrega publica código; no despliega la aplicación ni certifica capacidad de producción.
