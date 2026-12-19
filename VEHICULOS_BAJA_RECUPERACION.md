# Revisar una baja de vehículo sin repetirla

En `/manager/fleet/vehicles`, abre las acciones del vehículo y elige **Dar de baja**.
El diálogo conserva la ficha seleccionada aunque se actualice el catálogo. Revisa
placa, modelo y consecuencias antes de confirmar. No se solicita una baja sin
la revisión de edición válida de esa ficha.

Mientras se envía la solicitud, no puede cerrarse el diálogo ni enviarse una segunda
baja. El servidor conserva sus permisos y su comprobación `If-Match`. Un acuse
coherente del vehículo en BAJA permite mostrar el aviso de éxito y recargar la lista.

Si la respuesta falla o no identifica correctamente la baja, el diálogo ofrece
**Consultar estado actual**. Esa acción hace GET sobre el vehículo seleccionado:
no reenvía PATCH, no cambia revisiones para reintentar y no deduce el resultado a
partir de la presencia o ausencia de una fila en una búsqueda filtrada.
Una consulta inválida conserva el contexto y permite repetir solo la lectura.

**Estado consultado: Dado de baja** significa que la lectura observó BAJA. No
atribuye la modificación a la petición anterior. Si aparece Activo o Mantenimiento,
tampoco se habilita un reenvío desde ese intento. Para preparar otra acción,
revisa la ficha actual y sus consecuencias.

Cerrar y reabrir el diálogo conserva el bloqueo durante la vida de ese catálogo,
incluso si una recarga muestra todavía una fila activa. También se evita repetir
una baja ya reconocida cuando falla la actualización del inventario. Este bloqueo
es memoria de la página; no sustituye los controles del servidor ni una garantía
de idempotencia persistente. Una recarga completa o una pestaña distinta no lo
conservan. No se añade almacenamiento persistente de datos privados.

Los conflictos mantienen **Cerrar y actualizar** y el botón de baja deshabilitado.
Los errores de recuperación se explican dentro del modal. Los detalles privados
del transporte no se muestran. Al desmontarse el diálogo o cambiar credenciales,
las respuestas anteriores se descartan.

Los escenarios automatizados usan una API sintética, incluyen éxito, respuesta
perdida, acuse ajeno y recarga fallida, y no modifican vehículos reales. Conservan
capturas a 320 y 390 px. La aceptación con cuentas y datos del negocio continúa
siendo necesaria antes del lanzamiento.
