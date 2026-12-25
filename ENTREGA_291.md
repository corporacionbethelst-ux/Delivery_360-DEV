# Entrega 291: consultas de flota cancelables y recuperación de la espera

El inventario completo de vehículos y el directorio de repartidores bloqueaban sus
controles mientras esperaban una lectura. Ahora muestran «Cancelar consulta» y un
límite total de 30 segundos para la espera de la pantalla. Cancelar habilita de
inmediato los filtros y otra consulta explícita; no genera un error ni un reintento.
La cancelación aborta el transporte del navegador. El servidor podría haber recibido
ya la lectura: no se modifican vehículos, repartidores, órdenes ni asignaciones.

Un control compartido conserva la propiedad de cada petición. Una respuesta, error
o finalización de una consulta retirada no puede mostrar datos, abrir un modal,
liberar los controles ni cancelar el transporte de una consulta posterior. Al salir
de la pantalla o cambiar credenciales se aborta la lectura y se retira su temporizador.
Los límites y verificaciones de sesión y exportación existentes se conservan.

Si vence el límite, los controles se liberan y aparece un modal central. Una nueva
consulta requiere pulsar el botón; se conservan los filtros, se retiran los resultados
anteriores y no se descargan archivos antiguos. Los avisos de cancelación aparecen
abajo a la derecha. Se mantienen tarjetas, colores, alcance y navegación anteriores.

## Comprobación

- Ve a `/manager/fleet/riders/directory` o `/manager/fleet/vehicles/inventory`
  como Gerente o Superadmin. Introduce filtros y consulta.
- Con una lectura demorada, pulsa «Cancelar consulta»: los controles deben quedar
  disponibles sin resultados ni exportaciones de la petición cancelada.
- Consulta de nuevo. Una respuesta tardía de la anterior no debe reemplazar el
  resultado nuevo ni habilitar controles durante otra lectura pendiente.
- Al superar 30 segundos, revisa el modal, ciérralo y consulta explícitamente.
  Cambiar cuenta o salir debe retirar la lectura y sus datos privados.

Se añaden 22 regresiones de interfaz/control, 40 verificaciones de navegador con
ambos roles a 320/390/1280 y 17 comprobaciones en el laboratorio con API real.
El laboratorio no crea fixtures nuevos ni escribe datos de negocio; compara las
30 tablas originales protegidas, incluidos ambos historiales de vehículos.
Los retrasos se inyectan deliberadamente en el transporte. Los reintentos explícitos
usan la API real; el ensayo de recuperación y todos los recorridos previos siguen
siendo obligatorios. Las cifras aprobadas finales se registran en el PR y su CI.

No cambian el backend, sus contratos, permisos, modelos, migraciones ni dependencias.
El CI conserva los pasos anteriores y añade un escenario para esta funcionalidad.
Preparación productiva: 22/35 criterios (63%), con 13 criterios externos pendientes.
La aceptación de usuarios y las comprobaciones del servidor definitivo no se
sustituyen por las pruebas automáticas de esta entrega.
