# Alta de zonas: confirmación y revisión manual

Gerente o Superadmin abre «Nueva Zona» en `/manager/fleet/zones`, completa
nombre, código, tiempo estimado, prioridad y color y pulsa «Crear Zona».
El código se recorta y pasa a mayúsculas conservando sus espacios interiores.
Los campos y el cierre permanecen bloqueados durante el envío. No se configuran
tarifas USD ni factores de bonos mediante este formulario.

| Resultado | Comportamiento | Siguiente acción |
| --- | --- | --- |
| UUID y todos los valores enviados coinciden | Registro confirmado; sin consulta ni navegación automática | Abrir ficha, actualizar catálogo o preparar otra zona explícitamente |
| Consulta posterior falla | Registro sigue confirmado; sin repetir POST | Volver a consultar cuando corresponda |
| Red, respuesta inválida o rechazo desconocido, incluido 409 | Resultado incierto; reenvío bloqueado al reabrir | Cerrar el modal y actualizar/buscar manualmente en el catálogo |
| Rechazo conocido 400/422 | Campos corregibles, mensaje privado fijo | Revisar y enviar expresamente la corrección |
| 401/403 | Datos retirados; sin reenvío | Revisar el acceso |

La búsqueda local abarca hasta 100 zonas cargadas. Encontrar un código no
atribuye su creación a la solicitud anterior; no encontrarlo tampoco demuestra
que fallara. Salir o recargar la página descarta el borrador y su barrera local.
No hay comprobante persistente ni idempotencia distribuida. Antes de iniciar
otra alta tras un resultado incierto, el responsable debe aclarar lo ocurrido.

Una respuesta de catálogo inválida no sustituye la última lista válida ni
se presenta como lista vacía. «Consulta no confirmada» requiere una lectura
explícita; una lista vacía válida sí muestra «No se encontraron zonas».
Los recuentos desconocidos continúan como no informados. Las tarifas y factores
usan sus consultas y revisiones independientes; el Operador puede consultarlos
desde la ficha, con los metadatos deshabilitados y sin controles de escritura.

Las pruebas de navegador interceptan todas las API con cuentas y datos
sintéticos, bloquean escrituras inesperadas y no utilizan la base de negocio.
Cubren respuesta perdida, confirmación seguida de lectura fallida, acuse
contradictorio, rechazo corregible, acceso rechazado, Operador y catálogo inválido
en 320/390 px. Comprueban modales centrales, ausencia de desbordamiento,
acciones accesibles y mensajes sin diagnósticos remotos. Los contratos cubren
además envíos simultáneos, cambios de sesión y respuestas tardías.

Continúan pendientes la recuperación de edición/eliminación de metadatos y
su concurrencia condicional; esta entrega no cambia sus contratos de servidor.
