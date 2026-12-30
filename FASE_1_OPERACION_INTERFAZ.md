# Fase 1: operación e interfaz

Continuidad de la entrega 320. Se agrupan recuperación de solicitudes,
navegación privada, turnos y control de aceptación en un bloque revisable.
La integración técnica exige CI completo aprobado. Los dos criterios humanos
operations.acceptance y frontend.devices permanecen pendientes de responsables.

## Mejoras incluidas

- El catálogo habitual del repartidor descubre los avisos de cambios de entrega
  de la 320 por cuenta/pestaña, aunque la orden no esté en el filtro o página.
  Los cuerpos mal formados permanecen ocultos y no se borran. El acceso al detalle
  se liga al montaje, cuenta, rol y generación de credenciales; solo navega.
- Las lecturas 401/403 retiran las identidades de recuperación del catálogo.
  Un error transitorio posterior no restaura el acceso; lo hace una lectura
  autorizada. Se conservan los avisos para revisión futura. El mismo indicador
  de denegación retira avisos operativos del catálogo de Operadores.
- El catálogo de turnos descubre la programación pendiente existente sin
  exponer repartidor, horario o notas del recordatorio. La revisión vuelve
  al flujo anterior; no crea otro turno ni consulta un comprobante por sí sola.
  La navegación se bloquea tras denegación y los diálogos quedan sobre avisos.
- Aceptación local incorpora un control de cinco casos operativos y cinco de
  interfaz. Filtrar no elimina resultados: JSON y recorrido conservan los quince
  casos, incluidos los financieros. Las declaraciones no acreditan aceptación.
- El texto de pendientes se calcula desde el catálogo. Se elimina la discrepancia
  que mostraba trece cuando el catálogo vigente contiene doce.
- Se conserva el diseño azul/violeta y los controles se verifican en escritorio,
  móvil vertical 320/390 y horizontal 844x390 en los recorridos ampliados.

## Matriz de los diez recorridos

| Caso | Qué comprobar | Evidencia automatizada que debe aprobar | Cierre humano |
|---|---|---|---|
| op.create | Una creación y precio USD exacto | Creación, comprobantes y ciclo de vida existentes | Pendiente |
| op.assign | Asignación, identidades y recuperación | Asignación compartida, catálogo y ciclo real existentes | Pendiente |
| op.deliver | Recolección, OTP incorrecto/autorizado y cierre único | Ciclo real ampliado, pérdida de respuesta y recuperación desde catálogo | Pendiente |
| op.incident | Incidencia/cancelación y efectos conservados | Ciclo de vida y regresiones de cancelación existentes | Pendiente |
| op.shift | Programación, conflictos y asistencia sin duplicados | Turnos sintéticos/reales ampliados, comprobante original y aviso en catálogo | Pendiente |
| ui.desktop | Lista, detalle, filtros y páginas del servidor | Catálogos gerencial/operador/repartidor y panel de fase | Pendiente |
| ui.mobile | Controles en dispositivos y orientaciones habituales | Geometría, foco e hit-test en navegadores de producción | Pendiente |
| ui.feedback | Modales centrales y avisos inferiores derechos | Errores, cancelación de confirmaciones y capas de turnos | Pendiente |
| ui.sessions | Roles, sesiones y retirada de datos/acciones | Límites de sesión y catálogos privados, denegación y revalidación | Pendiente |
| ui.recovery | Respuesta perdida, recarga y consulta explícita | Entregas, turnos, creación y continuidad de declaraciones | Pendiente |

Los resultados efectivos, SHA y artefactos se registran en el cierre del PR.
Se preservan las suites previas, los 49 escenarios funcionales, datos originales
protegidos y ensayos de carga. No se cambia backend, dinero, migraciones, cuotas,
dependencias o workflows.

## Revisión por responsables

1. Instalar la revisión integrada y abrir /manager/admin/acceptance con
   Superadmin o Gerente. Indicar SHA Git completo instalado, equipo y navegador.
2. Iniciar la ronda y pulsar Trabajar fase 1. Usar perfiles de navegador separados
   para administración y repartidor; no compartir credenciales.
3. Con una orden A controlada, crear, asignar y entregar. El OTP incorrecto
   debe rechazarse; si falta el autorizado, declarar Bloqueado, sin omitirlo.
4. Usar otra orden B para incidencia/cancelación. Revisar también un turno,
   asistencia, estados e historial sin repetir escrituras.
5. Revisar los cinco casos de interfaz, incluidos móvil vertical/horizontal,
   pérdida de respuesta, filtros, errores y cambio de sesión.
6. Registrar resultado real y observación breve de fallos/bloqueos sin OTP,
   tokens, contactos, datos de clientes o referencias bancarias.
7. Descargar el JSON privado de quince casos y el recorrido compartible.
   Ocultar los financieros no los elimina; una ronda de fase 1 sigue parcial.
8. Contrastar revisión, dispositivos y evidencias con los responsables.
   Diez conformes declarados no actualizan automáticamente el 23/35.

Los avisos locales no son comprobantes, colas ni bloqueos entre dispositivos.
Abrir revisión o retirar un aviso no confirma rechazo ni cancela peticiones
iniciadas. La autorización y concurrencia del servidor se mantienen.
