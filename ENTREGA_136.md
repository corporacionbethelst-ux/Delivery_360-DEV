# Entrega 136 — creación de turnos con comprobante persistente

La programación desde `/operator/shifts/new` envía ahora la clave aleatoria que
ya conserva antes del POST como `Idempotency-Key`. La API registra en una misma
transacción el turno y un comprobante separado por **actor autenticado + UUID**.
Solicitudes concurrentes con esa identidad y el mismo contenido devuelven el
mismo turno. Un contenido distinto responde 409 y no modifica el original.

## Contrato y compatibilidad

- `POST /api/v1/shifts` acepta el encabezado opcional. Tanto la primera creación
  como su repetición válida responden 201 con el contrato existente. La respuesta
  contiene el **estado actual** del mismo turno, no una copia congelada del alta.
- Cada intento comprueba usuario activo y rol operativo antes de usar la clave.
  La misma clave en otra cuenta es una solicitud independiente. Otra clave en
  la misma cuenta también lo es: no se deduplican horarios por parecido.
- UUID de 32 dígitos o representación con guiones; las variantes representan la
  misma clave. Una clave inválida responde 422 antes de escribir.
- El hash SHA256 versionado conserva identidad de repartidor, horario efectivo
  UTC, notas y entrada `zone`. Esta última mantiene su comportamiento anterior:
  la zona presentada se obtiene del repartidor, no del cuerpo de creación.
  Notas vacías y ausentes son distintas; offsets equivalentes son iguales.
- Un bloqueo de fila del actor serializa las creaciones con clave en PostgreSQL;
  la clave primaria compuesta añade una restricción independiente. La transacción
  exterior conserva commit/rollback. Un fallo antes del commit no consume la clave.
- Sin encabezado se conserva la creación independiente anterior. Los adaptadores
  internos sin clave tampoco cambian. El protocolo no deduplica solicitudes con
  claves diferentes ni envíos antiguos que carecían de comprobante.
- CORS permite explícitamente `Idempotency-Key` para los orígenes configurados,
  sin ampliar orígenes ni sustituir autenticación por el encabezado.

## Conservación y operación

Aplicar **`alembic upgrade head` antes de usar el frontend nuevo**. La migración
aditiva `20261128_shift_creation` crea `shift_creation_receipts`: no altera ni
reinterpreta turnos, asistencia o importes históricos. El comprobante guarda
actor, clave, hash, ID de turno y fecha; no duplica las notas ni credenciales.
Las referencias RESTRICT impiden borrar indirectamente el turno o actor asociado.
La eliminación permanente del repartidor comprueba estos comprobantes bajo
bloqueo y responde 409 con una explicación antes de borrar. La creación con clave
coordina el mismo bloqueo: si el perfil ya fue eliminado, responde 404 sin consumir
la clave. No suspende perfiles automáticamente ni elimina historial para forzar
el borrado. PostgreSQL comprueba también la carrera entre ambas operaciones.
No hay vencimiento automático, endpoint para eliminar comprobantes ni reenvío
forzado. Un borrado SQL de un comprobante perdería su garantía y exige un
procedimiento independiente; no hacerlo en operación normal.

El downgrade de base se rechaza expresamente para evitar olvidar solicitudes
confirmadas. Revertir únicamente la aplicación conserva la tabla aditiva y los
comprobantes. No aplicar un downgrade destructivo como procedimiento de reversión.

La interfaz conserva revisión modal, bloqueo de doble clic y recuperación GET;
**no repite automáticamente POST** ni presume que una coincidencia de horario
procede de su solicitud. Los recordatorios antiguos siguen tratándose como
evidencia local incierta. No se guardan notas para reconstruir un reenvío tras
recargar. Un resultado actual ya finalizado puede no satisfacer la comprobación
visual del alta; se revisa mediante consulta, sin crear otro turno.

## Verificación exigida

Pruebas HTTP de permisos, claves inválidas, offsets, conflicto de contenido,
lectura del estado posterior y compatibilidad. PostgreSQL real comprueba cuatro
solicitudes concurrentes, carreras con contenido distinto, alcance por actor,
rollback, integridad referencial y migración sobre turnos existentes.
El navegador de producción verifica el encabezado, los modales y dispositivos
móviles. El laboratorio real conserva la pérdida simulada del acuse: una creación
UI, tres transiciones y tres solicitudes deliberadas con la misma clave (dos
lecturas idempotentes del resultado y un conflicto). Retira sus fixtures y compara
las 25 tablas protegidas, incluido el nuevo registro. El ensayo no envía pagos ni
avisos externos. CI completo y restauración deben aprobar antes de integrar.

Continúan aceptación del usuario, infraestructura, capacidad y homologación de
proveedores. Este protocolo no acredita presencia física, GPS ni pago bancario.
