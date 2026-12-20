## Actualización 199: revisiones condicionales de metadatos

El cliente actualizado usa PATCH/DELETE /zones/{id}/metadata con If-Match. Una revisión ausente no permite enviar; un servidor sin ese endpoint no provoca un fallback. ZONE_METADATA_CONFLICT exige GET explícito, revisión válida y una nueva acción con datos actuales. Un 409 desconocido conserva incertidumbre. El backend bloquea la zona y revalida al actor después de esperar. DELETE valida el estado antes de desasignar repartidores y confirma la revisión retirada. Precios y factores no invalidan esta revisión operativa.

Es una revisión de contenido, no contador ni acuse de idempotencia persistente. Volver a los mismos valores produce la misma revisión. Las rutas antiguas conservan compatibilidad y no exigen precondición: actualizar todos los clientes es necesario. Los límites y descripción siguientes documentan la entrega 198 anterior; su pendiente de concurrencia condicional queda atendido para los consumidores del protocolo nuevo. Ver ENTREGA_199.md.

# Operaciones de zonas: confirmación y lectura independiente

Gerente o Superadmin puede guardar metadatos de `/manager/fleet/zones/{id}`
y confirmar la eliminación desde esa ficha o desde el catálogo. La zona debe
tener una identidad cargada y válida antes de habilitar esas acciones.
El Operador conserva las consultas permitidas por el backend, sin alta,
guardado ni eliminación. Tarifas USD y factores usan sus controles independientes.

| Resultado | Estado y siguiente acción |
| --- | --- |
| PATCH con ID y nueve campos enviados coincidentes | Confirmado. Volver al catálogo o cargar expresamente la ficha antes de otra edición |
| DELETE con ID solicitado y mensaje real esperado | Confirmado. Volver al catálogo; en el propio catálogo, actualizarlo expresamente |
| Lectura posterior a un acuse falla | El acuse sigue confirmado. Consultar de nuevo sin repetir la escritura |
| Red, acuse incompleto/contradictorio o rechazo desconocido | Bloqueado. Consultar la ficha original por GET sin repetir PATCH/DELETE |
| GET de recuperación encuentra una ficha o devuelve 404 | Observación independiente; no atribuye éxito, fallo ni autoría. Se conserva el bloqueo |
| Rechazo conocido 400/422 | Revisar y corregir; cualquier nuevo envío requiere una acción explícita |
| 401/403 | Borrador retirado y escrituras bloqueadas; revisar el acceso |

Un envío incierto no se desbloquea automáticamente después de consultar. El
backend no ofrece revisión condicional de metadatos, de modo que una lectura
no prueba que un envío anterior no pueda terminar más tarde. Salir o recargar
descarta la barrera local; el responsable debe aclarar el resultado antes de
preparar otra escritura. Tampoco hay coordinación persistente entre pestañas.

El guardado normaliza nombre, código, descripción y color conforme al servicio.
Admite tiempos enteros de 1–240 minutos, código de hasta 20 caracteres, nombre
de hasta 100 y coordenadas finitas dentro de ±90/±180. Cero es una coordenada
real; vacío significa null. No se mandan tarifas, multiplicadores ni una revisión
inventada. Los campos no reciben valores por defecto tras una lectura fallida.

El diálogo conserva su estado al cerrarse. En el catálogo se puede reabrir desde
«Revisar eliminación pendiente» aunque la búsqueda o una recarga oculten la fila.
La identidad de la confirmación pertenece a la ficha cargada. Los botones se
reservan inmediatamente para impedir dobles clics y permanecen visibles en el
pie del modal móvil, con cuerpo desplazable y mensajes privados fijos.

Los ensayos de navegador interceptan todas las API con identidades y datos
sintéticos; rechazan cualquier escritura inesperada. Comprueban los dos flujos
de eliminación, guardado, acuses perdidos o contradictorios, permisos, recargas
fallidas, ausencia de atribución por 404 y ausencia de escrituras financieras.
Las pruebas unitarias cubren además sesiones, roles, cuentas, desmontaje y
respuestas tardías. Esto no reemplaza la aceptación con los dispositivos reales
de los responsables ni la validación de producción.
