# Entrega 145 — comprobantes de creación de órdenes en el servidor

La creación anterior no tiene una identidad persistente de solicitud. Esta entrega
prepara el protocolo del servidor; la pantalla de la entrega 144 conserva su
protección local y todavía no utiliza el protocolo nuevo.

## Contrato aditivo

- POST /api/v1/orders/creation-requests/{request_key}: UUID generado por el cliente,
  cuerpo OrderCreate existente, roles Superadmin/Gerente/Operador. Devuelve 201 con
  versión, actor, clave, order_id, fecha del comprobante y resumen monetario USD
  original. La misma cuenta/clave/huella devuelve el mismo comprobante. Otra huella
  válida devuelve 409. Otra cuenta tiene un espacio de claves independiente.
- GET de la misma ruta recupera el comprobante de la cuenta autenticada sin otro
  POST. Un 404 no autoriza a reenviar: una primera transacción podría seguir en curso.
  No acepta actor_id del cliente. Otro responsable, incluido Superadmin, no obtiene
  el comprobante ajeno. Las respuestas de éxito y ausencia usan private, no-store.
- POST /api/v1/orders conserva cuerpo, respuesta, roles y creación independiente.
  No se convierte silenciosamente una solicitud antigua en una solicitud con clave.

El comprobante contiene revisión de precio original uno, moneda y subtotal/envío/
total decimal exacto. No contiene nombres, teléfonos, direcciones, artículos ni
credenciales. Conserva la huella SHA-256 versionada del cuerpo validado con defaults
expandidos y precios canónicos. Los demás campos se conservan en la huella incluso
si el endpoint anterior no los persistía: un cambio requiere una clave nueva.
El valor declarado se valida contra el precio; omitido y equivalente explícito no
crean una diferencia ficticia. No se guardan payloads personales adicionales.

## Atomicidad y permisos

Orden, asignación inicial opcional y comprobante se escriben en una transacción.
Un advisory lock transaccional PostgreSQL por actor/clave serializa consumidores;
la clave primaria compuesta y las FK RESTRICT conservan la identidad. Una colisión
del identificador de lock solo serializa solicitudes adicionales, sin confundir
sus identidades. No se toma un lock exclusivo de User antes del lock de Rider:
se conserva el orden del coordinador de asignación. Antes del commit se releen
actividad, rol y token_version bajo lock compartido de User. Si fueron revocados,
se revierte todo. El replay no vuelve a asignar, generar external_id, calcular SLA,
modificar estado, cobrar ni entregar. El modelo de respuesta se valida antes del
commit. No existen reenvíos automáticos.

El resumen original se conserva aunque luego cambien precio, revisión, asignación
o estado de Order. El estado actual se consulta por la API de detalle existente.
No se devuelve una orden editada como si fuera la respuesta original de creación.

## Migración y límites

20261130_order_creation añade order_creation_receipts después de la migración de
turnos, sin backfill ni cambios de órdenes históricas. La reversión de aplicación
conserva la tabla; el downgrade destructivo se rechaza expresamente. Sin caducidad
ni limpieza automática de claves. Conservar la tabla en respaldos/restauraciones.

Las pruebas nuevas cubren HTTP, compatibilidad, aislamiento entre cuentas, resumen
original, rollback, concurrencia de sesiones reales, cambios de permisos antes de
commit y FK de conservación. CI exige el bloque PostgreSQL antes de la suite completa.
El frontend y las dependencias no cambian. Continúa pendiente conectar el formulario
al protocolo y distinguir recordatorios locales v1 de solicitudes con comprobante.
No migrar el nonce v1 fingiendo que fue enviado. Continúan pendientes aceptación,
capacidad representativa y requisitos externos descritos en PRODUCCION_PENDIENTES.md.
