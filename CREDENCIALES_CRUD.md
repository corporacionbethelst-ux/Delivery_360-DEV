# Adaptador interno de credenciales compatible

`app.crud.user.user` conserva `create_with_password`, `update_password` y
`deactivate`. `get_by_email` usa el lector canónico compartido, con búsqueda
independiente de mayúsculas/espacios y sin elegir entre duplicados históricos.
Son operaciones internas confiadas: el consumidor debe autorizar
la acción. No sustituyen los endpoints de administración ni añaden permisos al
CRUD genérico heredado de CRUDBase. No se localizaron consumidores de estos tres
métodos en rutas/servicios del repositorio; se conserva la prueba compatible de
actualización de contraseña y se añaden sus contratos de persistencia.

## Unidad de trabajo

Usa una AsyncSession dedicada, sin objetos nuevos, eliminados o modificaciones
pendientes. Los métodos poseen commit/rollback, como los servicios de cuenta.
Si hay cambios pendientes, responden con HTTP409 antes de iniciar la operación;
el consumidor conserva su unidad de trabajo y decide guardarla o descartarla.
Una operación ya iniciada hace rollback ante cualquier excepción o cancelación.
No compartas la sesión simultáneamente entre tareas.

En actualización y desactivación, carga el User en esa misma sesión antes de
llamar al método. Objetos transitorios, desasociados o de otra sesión se rechazan
con409. Los atributos expirados se recargan explícitamente bajo bloqueo, evitando
lazy IO. Una fila que desaparezca se rechaza con404. Una versión de tokens agotada
impide el cambio con409 y rollback; no se reinicia el contador.

## Compatibilidad y concurrencia

Crear usa la normalización y reserva de correo compartidas por los servicios de
cuenta. Dos creaciones concurrentes de correo equivalente no pueden confirmar
dos cuentas. El adaptador mantiene su comportamiento anterior de `is_active=True`
al crear; para altas administrativas usa los endpoints y su política de negocio.

Cambiar contraseña mantiene el bloqueo de la cuenta durante el hash y conserva
los metadatos vigentes. El hilo recibe función y cadena de contraseña; ni la
sesión SQL ni el User salen del bucle. Usa PASSWORD_WORK_CAPACITY existente,
cuatro reservas por defecto, y rechaza saturación con503/Retry-After2. No reintenta
ni calcula un hash alternativo tras un fallo. El hash, la limpieza de recuperación
y la revocación se confirman juntos.

Desactivar una cuenta activa incrementa token_version dentro de la misma
transacción. Dos desactivaciones simultáneas producen una sola baja y un solo
incremento. Una revocación distinta concurrente conserva su propio incremento.
Reactivar la cuenta no rehabilita tokens emitidos antes de su desactivación.
Se mantienen los datos históricos y los demás campos de la cuenta.

## Verificación

Desde backend, con dependencias de desarrollo del proyecto:

```sh
PYTHONDONTWRITEBYTECODE=1 pytest tests/test_crud_credential_work.py -q
TEST_DATABASE_URL=postgresql://USUARIO@127.0.0.1:PUERTO/test_delivery PYTHONDONTWRITEBYTECODE=1 pytest tests/test_crud_credential_postgresql.py -q
```

Los nueve casos PostgreSQL requieren una base explícita con nombre test_ y crean
un esquema exclusivo que eliminan al terminar. No se ejecutan contra una base de
negocio ni usan datos originales. Sin TEST_DATABASE_URL se omiten localmente;
el CI la configura y exige que pasen junto con la suite completa.

La mejora cubre estos tres métodos internos. Los métodos CRUDBase heredados, las
interfaces externas y los adaptadores Redis legados conservan su revisión separada.
No convierte el ensayo de laboratorio en certificación de producción.
