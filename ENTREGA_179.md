# Entrega 179 — credenciales del CRUD compatible sin bloquear y con revocación

La revisión de consumidores encontró dos cálculos bcrypt directos en métodos
asíncronos de `CRUDUser` y una desactivación sin incremento de versión de tokens.
Las rutas públicas ya usan servicios protegidos; esta entrega cierra esos tres
métodos del adaptador interno y su búsqueda de correo, sin redirigir rutas
ni inventar autorización.

- `get_by_email` comparte el lector canónico: encuentra las nuevas cuentas ante
  mayúsculas o espacios y no elige una identidad si hay duplicados históricos.
- `create_with_password` usa la reclamación canónica de correo y el pool acotado
  de contraseñas. Conserva nombres, rol, teléfono y el contrato histórico de
  creación activa de este adaptador. El bloqueo de correo dura hasta el commit;
  el duplicado se rechaza antes de calcular el hash.
- `update_password` recarga la cuenta bajo bloqueo de fila, calcula solo el hash
  en el trabajador, borra la recuperación e incrementa la versión en la misma
  transacción. Una instancia ORM antigua no sobrescribe metadatos concurrentes.
- `deactivate` recarga bajo el mismo bloqueo, desactiva e invalida tokens una vez.
  Repetir una desactivación ya confirmada no añade otra revocación. Reactivar la
  cuenta después no devuelve validez a sus JWT anteriores.

Los tres métodos rechazan cambios ORM pendientes antes de consultar, guardar o
hacer rollback; no los descartan ni confirman por accidente. Actualización y
baja requieren una instancia persistida en la sesión llamante. La identidad ORM
permite recargar atributos expirados sin IO implícito. Los errores de los métodos
iniciados, incluida cancelación, hacen rollback. El pool existente conserva su
cota por proceso y el rechazo 503/Retry-After2 por saturación.

Añade 38 contratos locales y nueve PostgreSQL, incluidos progreso de otra petición,
hash compatible, rollback/cancelación, sobrecarga, cambios pendientes, objetos
ajenos/desasociados, expiración, duplicados, bloqueos reales, dos bajas simultáneas,
revocación concurrente, datos antiguos y agotamiento de versión. La prueba de dos
bajas contempla que PostgreSQL puede poner al segundo detrás del primer esperador.
Las pruebas originales se conservan; el control temprano suma 510 y la suite
completa 4.613 backend (dos omisiones de SDK opcionales), 4.323 frontend y 171 de
herramientas. Estos resultados se deben verificar en el commit que se integre.

La publicación de 178 quedó cerrada: main29c681f, CI49599064929 aprobado,
inventarios por digest AMD64/ARM64 y ambas exportaciones GHA verificadas.
Se conservan los 28 escenarios de negocio, 50 sesiones distintas y restauración.
Sin cambios de frontend, rutas, políticas HTTP, dinero, JWT, Redis, esquema,
paquetes o despliegue. Ver CREDENCIALES_CRUD.md para alcance y uso.

Continúan la aceptación de responsables, carga mixta sostenida/SLO, hardware,
infraestructura, proveedores y adopción/retiro de interfaces Redis legadas externas.
El frente de rendimiento sigue 2/4 (50%) y el cuadro global22/35 (~63%);
las pruebas del adaptador no certifican capacidad productiva.
