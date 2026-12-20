# Edición y resultados inciertos de vehículos

En `/manager/fleet/vehicles/{id}`, carga primero una ficha válida como Gerente o
Superadmin. Se conservan los campos técnicos, el estado, notas, seguro y vínculos
de asignación existentes. El editor usa la revisión de la ficha leída; no obtiene
otra revisión silenciosamente para salvar un conflicto.

Al guardar, la pantalla bloquea los campos y despacha un solo PATCH condicional.
El éxito requiere un acuse con identidad, revisión y datos coincidentes. Una
respuesta HTTP correcta con contenido incompleto, ajeno o diferente se trata como
resultado sin confirmar. El aviso de éxito no programa una navegación posterior.

| Resultado | Actuación |
| --- | --- |
| Acuse verificado | Guardado confirmado; volver al catálogo o consultar la ficha antes de preparar otra edición. |
| Placa duplicada o validación conocida | Reconocer el modal y corregir el borrador; se conserva su revisión. |
| Conflicto de revisión/asignación | Conservar el borrador bloqueado y consultar la ficha actual. |
| Transporte fallido o acuse inválido | No repetir el guardado. Revisar el modal y consultar antes de preparar otra acción. |
| Consulta fallida | No se recupera una ficha editable antigua. Repetir solamente la lectura. |
| Acceso rechazado o cambio de credenciales | Retirar el borrador privado y comprobar la sesión autorizada. |

«Consultar ficha actual» reemplaza el borrador por los datos actuales del servidor.
El modal lo explica antes de hacerlo. No es una consulta de comprobante, no prueba
quién modificó el vehículo y no confirma el resultado del envío anterior. Tras
leer, un guardado manual posterior es una nueva acción con la revisión observada;
no se activa automáticamente.

Cerrar el modal conserva el bloqueo de un resultado incierto dentro de esa ficha.
El estado no es una garantía entre pestañas o recargas: una nueva visita carga el
registro de nuevo. El backend conserva sus reglas CAS, placa única, asignación y
auditoría. No se alteran esas reglas ni se promete exactamente una edición.

El seguro se compara por fecha del calendario `America/Caracas`; cambiar de zona
horaria del dispositivo no adelanta artificialmente «Vence hoy». La fecha guardada
sigue siendo la recibida. Esta etiqueta no homologa documentos ni habilita pagos.

Pruebas: 48 contratos nuevos y ocho casos Chromium con respuestas sintéticas sobre
la página de producción. El CI conserva los recorridos funcionales reales previos,
los datos protegidos y la restauración. La aceptación de usuarios y dispositivos
habituales y la infraestructura definitiva siguen pendientes.
