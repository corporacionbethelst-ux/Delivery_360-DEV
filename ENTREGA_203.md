# Entrega 203 — recuperar eliminaciones pendientes al recargar

Base: main `28c06451297db78c29ee73fcf06e9cab316e1d46` (entrega202).
Su CI push50725653827 terminó con17 trabajos correctos. Se cotejaron los ZIP
release-images17409800506 y published-runtime-inventories17409760771 con tamaño,
SHA256 y revisión; manifiesto contra ambos constructores, cachés completas e
inventarios de73 paquetes bloqueados para AMD64 y ARM64.

## Comportamiento

Antes del POST, la pantalla reserva y verifica en sessionStorage la identidad
mínima: versión, cuenta, zona, revisión original y clave del comprobante. No
conserva tokens, nombres ni borradores. Si existe un registro pendiente, si está
malformado o si el almacenamiento no puede verificar la reserva, no envía.

Al volver a montar la pantalla o recargar la misma pestaña con la misma cuenta,
recupera el bloqueo y muestra un modal central con la clave conservada. No hace
GET ni POST automáticamente. El usuario puede consultar explícitamente el
comprobante; se cotejan cuenta, zona, clave, revisión y resultado completo. Un404,
un error o un comprobante contradictorio conserva el bloqueo y el registro.
Consultar la ficha tampoco demuestra quién eliminó la zona ni libera el envío.

Un comprobante válido retira solo la reserva correspondiente. Un rechazo
conocido400/422/428 o el conflicto de revisión específico también la retira. Una
denegación401/403 conserva el registro para consultar después con la cuenta
propietaria; las claves no se muestran a otra cuenta. Si no se puede retirar la
reserva, al recargar se recuperará conservadoramente como pendiente.

## Límites

La persistencia corresponde a la misma pestaña y origen mientras el navegador
conserve sessionStorage. No garantiza coordinación entre pestañas o dispositivos,
ni conservación tras cerrar la pestaña, limpiar datos o restaurar una sesión del
navegador. Abrir otra pestaña puede copiar su estado inicial sin compartir cambios
posteriores. Conservar la clave por separado sigue siendo necesario. No expira
registros automáticamente ni ofrece borrar una incertidumbre para reenviar.
No cubre la recarga de ediciones PATCH de metadatos.

El registro del navegador no acredita una eliminación ni sustituye autorización
servidora. Un registro incompatible o inaccesible bloquea escrituras de zonas:
conservar las claves y consultar comprobantes por la cuenta original antes de
cualquier intervención manual en los datos del navegador.

Se mantienen los modales centrales, colores y controles actuales. Sin cambios de
backend, API, base de datos, migraciones, dependencias o configuración productiva.
Los casos anteriores y comandos de CI permanecen; se agrega una prueba de
navegador de recarga y fallos de almacenamiento. Ver PRUEBAS_203.md y AVANCE_203.md.
