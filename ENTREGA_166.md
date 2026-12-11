# Entrega 166 — Coordinación de recuperación de contraseña

Los siete casos de concurrencia y revalidación de contraseña usan un plazo
acotado para toda la operación. Las carreras de dos y cuatro consumidores
sincronizan el cálculo mediante una barrera y esperan a todos los participantes
con TaskGroup, también cuando hay cancelación o error. Conservan la exigencia de
un único ganador, los rechazos de los demás y la invalidación del token.

Las pruebas de cambio de cuenta y expiración comparten el coordinador genérico
OperationPause. La adaptación RequestPause mantiene su interfaz y diagnóstico
HTTP para los 22 casos de la entrega anterior. Un rechazo esperado que ocurre
antes de la pausa no puede hacer pasar una prueba de revocación: debe llegar
después de la modificación concurrente. Las tareas se liberan, cancelan y esperan
antes de cerrar los recursos de la prueba.

Los hashes de preparación se calculan fuera del bucle asíncrono y el hash de
reemplazo se prepara solo para la variante de contraseña, antes de pausar la
operación. Se conservan las consultas, escrituras y aserciones de seguridad,
incluida la expiración mediante el reloj real de PostgreSQL.

Se añaden seis contratos del coordinador genérico y se conservan los diez de
RequestPause. El control temprano del CI comprende esos 16 contratos, los siete
casos de contraseña y los 22 casos anteriores: 45 en total, que también permanecen
en la suite completa.

No cambia el servicio de contraseña ni otro código de aplicación, interfaz,
datos, permisos, esquema o dependencias. Las otras suites conservan sus propios
mecanismos: esta entrega no certifica la eliminación de toda posible inestabilidad.
La aceptación operativa, capacidad representativa, infraestructura y homologación
de proveedores continúan pendientes.
