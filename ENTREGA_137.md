# Entrega 137 — recuperar el turno por su comprobante

Cuando se pierde la respuesta de una programación, la pantalla conserva el
recordatorio y ofrece **Consultar resultado del envío**. Esta acción consulta
el comprobante persistido por la cuenta y su clave: identifica el turno concreto
sin atribuirle una coincidencia de fechas. No vuelve a enviar la programación.

## Lectura privada y coherente

`GET /api/v1/shifts/creation-requests/{request_key}` exige sesión activa y los
mismos roles operativos que el resto del módulo. Busca exclusivamente por el
actor autenticado y el UUID; tampoco Superadmin puede consultar el comprobante
de otra cuenta mediante esta ruta. No acepta un actor proporcionado por el cliente.

Una sola consulta de negocio vincula comprobante, turno y perfil actual. Devuelve
`request_key`, `actor_id`, `shift_id` y el turno actual en el contrato existente.
La interfaz comprueba las tres identidades y valida el registro antes de mostrarlo.
No compara el estado actual con el antiguo formulario para deducir identidad:
el horario, notas o estado pueden haber cambiado después del alta original.
No se expone el hash de la solicitud ni se reconstruyen sus notas originales.

Las respuestas 200 y 404 llevan `Cache-Control: private, no-store`. Un comprobante
ajeno tiene el mismo 404 que uno inexistente. Una clave inválida responde 422.
No hay commit, creación, backfill ni cambio de asistencia durante esta lectura.
Los contratos históricos de OpenAPI y dependencias conservan sus hashes;
se registra y comprueba únicamente el delta exacto de la nueva ruta.

## Revisión desde la interfaz

El resultado aparece en una tarjeta de comprobación con estado y fechas de
Venezuela, enlace al turno identificado y un aviso sobre el estado consultado.
El recordatorio continúa bloqueando nuevas programaciones hasta que el usuario
revise y confirme su cierre. No se borra automáticamente al consultar.

Un fallo transitorio conserva el último resultado verificado, marcado como
pendiente de actualización. Un 401/403 oculta los datos privados; la recuperación
del acceso requiere una consulta autorizada explícita. Los errores se muestran
en el modal central y la consulta satisfactoria usa el aviso inferior derecho.
Los botones se adaptan al ancho móvil y conservan la estructura/color del módulo.

El resultado tardío de otra sesión o de un recordatorio reemplazado se descarta.
Si deja de poder leerse el almacenamiento local, el alta continúa bloqueada.

## Compatibilidad y límites

El 404 no demuestra que un alta no se haya completado: podría tratarse de un
recordatorio antiguo cuyo POST no llevaba clave, o de una transacción aún sin
confirmar. Se conserva la consulta manual de posibles coincidencias entre hasta
50 turnos, identificada como tal. Ninguna ausencia autoriza un POST automático.
Una clave y cuenta distintas siguen representando otra solicitud.

Se reutiliza la tabla y migración de la entrega 136; no se añade migración ni se
modifica historia. Al actualizar desde una versión anterior, aplicar las
migraciones existentes antes de arrancar la nueva versión. No cambia el permiso
de lectura general del turno, las transiciones, la moneda o los comprobantes
financieros, ni acredita presencia física o pago.

## Verificación

Las pruebas HTTP comprueban consulta única, ausencia de commit, cache, claves,
roles, aislamiento entre actores y lectura de un estado terminal. Las pruebas de
interfaz verifican identidades contradictorias, errores, cambios de sesión y de
recordatorio, almacenamiento inaccesible y ausencia de reenvíos automáticos.

Chromium comprueba las páginas de producción con recuperación exacta, horario
modificado, 404, 403 y geometría de controles a 320/390 px. El laboratorio real
revisa únicamente el horario/notas del turno desechable después de perder el
acuse: la consulta por comprobante debe encontrarlo pese a no coincidir con el
formulario original y volver a identificarlo ya finalizado. Conserva una creación
UI, tres transiciones y las tres repeticiones técnicas de idempotencia de 136;
retira todos sus fixtures y compara las 25 tablas protegidas originales.

Continúan aceptación del usuario, capacidad, infraestructura y homologación
externa indicadas en `PRODUCCION_PENDIENTES.md`.
