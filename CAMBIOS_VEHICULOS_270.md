# Edición administrativa con comprobante recuperable

Desde la ficha habitual de vehículo se abre `/manager/fleet/vehicles/{id}/administrative`.
Disponible para Gerente y Superadmin. Primero se consulta la ficha actual; después se
seleccionan los campos que se desean cambiar y se confirma en un modal central.
Se permiten modelo, color, año, vencimiento del seguro y notas. Modelo, año y seguro
conservan la restricción de vehículo sin asignación. Los demás flujos de flota siguen
usando sus rutas y validaciones existentes.

## Actualización e integridad

Antes de habilitar el backend o esta pantalla, aplicar `alembic upgrade head` desde
backend, con la configuración y copia de seguridad de la instalación. La migración
`20261226_vehicle_changes`, posterior a `20261225_vehicle_creation`, añade una tabla
sin modificar inventario, asignaciones ni comprobantes anteriores. El downgrade
que destruiría el historial está bloqueado. UPDATE, DELETE y TRUNCATE de los nuevos
comprobantes están bloqueados; no se deben desactivar estos controles en operación.

POST `/api/v1/vehicles/{id}/changes` recibe `Idempotency-Key` UUID y un cuerpo con
`expected_revision` y `changes` (solo campos seleccionados). Se conserva la revisión
completa existente de flota. Es una huella del contenido, no un contador monotónico:
volver al mismo contenido puede recuperar la misma revisión. Un envío explícito que
no altera valores crea un comprobante sin fabricar un evento de cambio de inventario.

La clave se vincula a cuenta, vehículo, revisión y cambios. Inventario, evento de
auditoría y comprobante se confirman en la misma transacción. Se comprueba de nuevo
la autorización después de las esperas antes del commit. La misma clave y solicitud
recuperan el original; otra solicitud con esa clave recibe 409. Una revisión antigua
sin comprobante confirmado recibe conflicto y no aplica parcialmente el cambio.

GET `/api/v1/vehicles/changes/{key}` consulta exclusivamente el comprobante de la
cuenta autorizada. Las respuestas son privadas y no se almacenan en caché HTTP.
Se validan las huellas del original completo y de la solicitud. El comprobante muestra
antes/después del envío original y `current_state_verified=false`. Puede consultarse
aunque el vehículo haya cambiado o se haya eliminado; nunca lo recrea. La ficha actual
se consulta por separado. Los UUID históricos se conservan sin FK de borrado.

## Respuesta perdida y referencias locales

La pantalla reserva y verifica la clave en sessionStorage antes de enviar. No guarda
el borrador ni reenvía automáticamente al recargar, consultar o cambiar de sesión.
Ante una respuesta incierta, conservar la clave y consultar el comprobante. Un 404
no prueba que el intento haya fallado: todavía puede confirmarse después.

Para reintentar se debe reconstruir exactamente la selección y los valores originales;
se conserva la misma revisión y clave. Una lectura actual independiente no cambia esa
revisión. La pestaña protege las respuestas tardías al cambiar de cuenta, credenciales
o ruta. Retirar una referencia confirmada exige revisar el modal y consultar de nuevo
la ficha antes de preparar otro envío; el historial del servidor se conserva.

Si no se dispone del original, se puede archivar la referencia local solo después de
preparar un archivo privado y confirmar que se guardó y se revisó con un responsable.
Ese archivo contiene únicamente esquema, versión, cuenta, clave, vehículo y revisión;
no contiene el borrador ni credenciales. Descargar no garantiza que el usuario haya
guardado físicamente el archivo. Archivar no cancela ni revierte el intento, no demuestra
su fallo y no impide que termine después. Hay que revisar su resultado antes de decidir
otro envío. Desde el mismo vehículo y cuenta se puede introducir manualmente la clave
del archivo y consultar el original sin reservar otra clave ni ejecutar un cambio.

## Verificación y recuperación

Las pruebas cubren concurrencia, conflictos de contenido/revisión, revocación durante
esperas reales de auditoría, autorización por cuenta, rollback completo, campos
seleccionados, Unicode, comprobantes después de eliminar el vehículo y ausencia de
reenvíos automáticos. Los ensayos de navegador usan ambos roles y anchos 320/390/1280.
El ensayo nativo conserva cuatro comprobantes reales de dos cambios por rol; elimina
solo los vehículos y eventos asignados a su propio fixture y verifica 29 tablas originales.
La recuperación compara filas y SHA256 de los nuevos comprobantes; un respaldo antiguo
que nunca tuvo la tabla se identifica como tal y no se reconstruye historia faltante.

Los resultados aprobados del CI y las evidencias de publicación se registran por SHA
fuera del código, en el PR y en la continuidad de esta entrega. No equivalen a aceptación
productiva por los responsables ni a una prueba del servidor definitivo.
