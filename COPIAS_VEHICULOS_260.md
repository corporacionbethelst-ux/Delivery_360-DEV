# Claves de vehículo entre sesiones

Gerente y Superadmin: Flota → Vehículos → Registrar con comprobante recuperable.
La ruta es `/manager/fleet/vehicles/registration`. Requiere el backend y la
migración de la250 (`20261225_vehicle_creation`); este bloque no añade migraciones.

1. Conserva el archivo de clave y, si quieres, abre «Conservar clave del vehículo
   en este navegador». Confirma «Conservar clave local del vehículo».
2. La copia usa IndexedDB, una sola posición por cuenta y navegador. Solo incluye
   `schema`, `version`, `actor_id` y `request_key`; no incluye borrador, placa,
   notas, credenciales ni el comprobante completo. Se confirma después del commit
   local. Una posición ocupada o dañada no se sustituye, aunque la clave coincida.
3. Después de cerrar pestaña/navegador, abre el formulario y pulsa «Recuperar clave
   del vehículo de este navegador». Abrir el modal no lee la copia. Pulsa «Leer
   clave local del vehículo» y revisa su UUID.
4. «Aplicar clave local del vehículo» vuelve a leerla y prepara el recordatorio de
   la pestaña. No reemplaza otro intento ni un diario dañado. La consulta al
   servidor requiere después «Consultar comprobante del vehículo».
5. Una copia local no demuestra que exista el registro. Un404 mantiene la clave;
   los reintentos de registro siguen requiriendo los datos originales, revisión
   y confirmación con la misma clave conforme a REGISTRO_VEHICULOS_250.md.
6. Tras consultar el comprobante original, «Revisar copia local del vehículo»
   permite leer y retirar solo la copia que coincide con ese comprobante completo.
   La retirada no borra el vehículo, el comprobante servidor ni el recordatorio
   de la pestaña. No se ofrece retirada sin verificación ni limpieza automática.

Dos pestañas compiten por la misma posición mediante transacciones readwrite:
la segunda conserva la primera copia y recibe un error privado. Esto coordina
copias locales, no escrituras de negocio, distintos perfiles, dispositivos o
claves nuevas. No es un respaldo automático. El modo privado, las cuotas, la
limpieza de datos del navegador o la pérdida del equipo pueden borrar la copia.
Guarda también el archivo privado para trasladarlo a otro equipo.

Cambio de cuenta, rol, credenciales, vista o selección retira controles y descarta
respuestas tardías. Una transacción local ya confirmada puede seguir conservada
para su cuenta; si la respuesta se pierde, lee la copia expresamente. Los errores
aparecen dentro del modal central; los avisos de confirmación, abajo a la derecha.

## Revisión offline opcional

Desde la raíz del proyecto, con Python y sin conexión a proveedores:

```sh
python -m scripts.vehicle_evidence_review --key clave.json --receipt comprobante.json --output revision-privada.json
```

`--receipt` es opcional. La clave se limita a4096bytes y el comprobante a64KiB;
se rechazan duplicados, enlaces, archivos no regulares, formatos desconocidos y
campos extra. El resumen se crea de forma exclusiva con permisos0600 y no incluye
identidades, placa, notas ni credenciales. Una salida existente no se reemplaza.

El resumen solo comprueba estructura y coincidencia interna. Mantiene
`authenticity_verified`, `current_state_verified`, `acceptance_verified` y
`changes_readiness` enfalse. No consulta, importa, crea ni certifica vehículos,
pagos, aceptación o capacidad. Una copia modificada coherentemente puede superar
la revisión: verifica el original en la aplicación con la cuenta autorizada.

Los perfiles temporales de los ensayos se crean fuera de los artefactos, en
`.local-test` ignorado porGit, y se cierran/eliminan al finalizar. Las pruebas
con API real reutilizan los dos comprobantes históricos de la250 y comprueban
29tablas originales sin cambios, incluida `vehicle_creation_receipts`.
