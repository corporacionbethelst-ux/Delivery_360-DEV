# Registro verificable de vehículos

Habilitar **después de aplicar `alembic upgrade head`**, incluyendo la migración
`20261225_vehicle_creation`. Es aditiva y conserva los vehículos existentes; su
downgrade destructivo está bloqueado. Publicar backend antes de usar la ruta nueva.
El POST anterior continúa funcionando con su protocolo y sus clientes actuales.

Gerente/Superadmin → Flota → Vehículos → «Registrar con comprobante recuperable».
Ruta: `/manager/fleet/vehicles/registration`. El formulario anterior mantiene un
acceso al flujo nuevo. Su comportamiento previo se conserva.

1. Completa y revisa los datos. La ruta nueva admite notas de hasta 5.000 caracteres.
2. Confirma expresamente el envío. Primero se conserva una clave mínima por cuenta
   y pestaña; luego se envía el registro. Si no se puede conservar, no debe salir POST.
3. Conserva la clave y el comprobante en privado. Son formatos diferentes: la clave
   solo contiene cuenta/UUID; el comprobante incluye placa, modelo y notas originales.
4. Si se pierde la respuesta, consulta el comprobante con el botón específico. No
   se reenvía al recargar, consultar ni aplicar una clave. Un 404 no cancela el intento.
5. Un reintento es expreso: revisa los datos y confirma la misma clave. Puede realizar
   el registro por primera vez si el intento anterior no llegó. Si la clave ya se
   confirmó con otro contenido, responde 409 y no se cambia el registro original.
6. Tras recargar, el borrador no se conserva. Puedes consultar con la clave guardada;
   si necesitas reenviar, vuelve a introducir y revisar los datos originales.
7. Para otra sesión/dispositivo, importa el archivo de clave de la misma cuenta o
   escribe su UUID. Revisa/aplica primero; consulta después. No sustituye otro intento.
8. Prepara otro registro solo después de verificar el comprobante y confirmar la
   retirada del recordatorio. El servidor conserva el comprobante y el vehículo.

El original no acredita asignación, estado actual o existencia: puede corresponder
a un vehículo editado o eliminado. «Consultar ficha actual» es una lectura separada.
Repetir la clave original después de borrar el vehículo devuelve el mismo comprobante;
no lo resucita. Claves distintas son acciones distintas y no se deduplican entre sí;
continúa la unicidad de placa existente. La reserva local no coordina otras pestañas.

La base bloquea UPDATE/DELETE/TRUNCATE del comprobante. Los UUID históricos no tienen
FK de borrado hacia vehículo o cuenta, para preservar el original sin alterar las
eliminaciones anteriores. Solo una cuenta existente/activa y autorizada puede leer
sus propios comprobantes. Una cuenta eliminada no recupera acceso por conservar un archivo.
No es una firma digital ni una prueba automática de aceptación.

Los errores se muestran en modal central; avisos abajo a la derecha. Cambiar cuenta,
rol o credenciales retira los datos visibles y descarta respuestas tardías. Un diario
corrupto se bloquea sin sobrescribirlo; requiere revisión técnica conservando el original.
No guardes credenciales ni compartas la copia completa con personas no autorizadas.

CI crea solo vehículos desechables con placa T250, simula perder la respuesta después
de confirmar y recupera por GET. Elimina sus vehículos/auditorías y conserva dos
comprobantes históricos para comprobar replay sin recreación y recuperación por hashes.
No elimina filas originales ni fuerza borrados de comprobantes para limpiar el ensayo.
