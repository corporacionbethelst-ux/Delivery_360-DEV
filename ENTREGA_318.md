# Entrega 318: asignación compartida y continuidad de envíos pendientes

El catálogo deja de mantener su propio formulario de asignación y dirige a
una vista dedicada con el flujo verificado que ya utiliza el detalle. Esto
conserva la confirmación mientras se procesa el envío, reúne las comprobaciones
de resultado y recuperación, y permite acceder a Operadores sin abrirles el
detalle financiero de Gerencia.

## Cambios

- Nueva ruta /manager/operations/orders/[id]/assignment, autenticada para
  SUPERADMIN, GERENTE y OPERADOR, con lectura de la orden, precios registrados
  y ManagerAssignment. No incorpora cobros, devoluciones, cotización ni edición.
  El detalle completo de Gerencia mantiene sus permisos anteriores.
- Asignar/Reasignar en el catálogo abre esa ruta y no envía PATCH/POST.
  Se elimina el formulario duplicado y sus continuaciones de mutación.
- Un panel violeta descubre los recordatorios ya existentes del detalle,
  separados por cuenta y pestaña, incluso si la orden quedó fuera de la
  consulta visible. No crea otro formato ni borra avisos mal formados.
- El catálogo bloquea asignación, cancelación y comandos de entrega de una
  orden pendiente de revisión. Revisa nuevamente el almacenamiento al
  despachar para detectar cambios posteriores al render.
- La cancelación comprueba que no haya una asignación pendiente antes de
  iniciar su PATCH. El componente compartido de asignación comprueba a su vez
  cancelaciones y recordatorios de asignación antes de guardar un nuevo envío.
- Las acciones del componente compartido quedan ligadas a la generación de
  credenciales de su montaje, incluida la consulta y el cierre del recordatorio.
  Una sustitución directa de credenciales no autoriza una continuación anterior.
- Se conserva el flujo existente: un comprobante manual coherente permite
  aceptar el resultado; la selección automática requiere además GET de
  confirmación de orden/repartidor/entrega. Una respuesta incierta conserva el
  aviso; recuperar exige GET explícito y confirmación local separada.
- Los avisos mantienen el diseño violeta/ámbar y las confirmaciones centrales.
  La nueva ruta y sus controles se comprueban a 320, 390 y 1440 px.

## Verificación

Pruebas nuevas cubren alcance por cuenta, almacenamiento restringido,
recordatorios mal formados, límites, navegación sin escritura desde el
catálogo, acceso por rol, recuperación compartida y filtros, bloqueo cruzado
con cancelaciones, doble clic, confirmación automática y credenciales
sustituidas antes de enviar o cerrar.

El navegador utiliza páginas de producción con API sintética de loopback.
Permite exactamente un PATCH manual con respuesta perdida y un POST automático
seguido de GET; verifica la continuidad entre catálogo/vista dedicada,
recarga, consulta fallida, retiro explícito y geometría de confirmación.
No realiza escrituras en datos del negocio. Los ensayos previos del detalle y
de cancelación se conservan.

El cierre del PR registra el SHA fuente, resultados efectivos del CI,
publicación previa de la 317 y merge normal en main. No se alteran backend,
contratos financieros, umbrales, cuotas ni duración de capacidad: 50
repartidores, 900 segundos, 15 órdenes y p95 global por endpoint ≤ 1000 ms.

## Límites

Los avisos son locales y no equivalen a idempotencia de servidor, bloqueo
entre dispositivos/pestañas ni atribución del GET a un intento previo.
Cerrar un aviso no prueba rechazo y no cancela una petición ya iniciada.
Los controles descritos protegen el catálogo y el flujo compartido; la
autorización y concurrencia del backend permanecen obligatorias.

Se preserva el formato anterior del recordatorio de asignación, que incluye
referencias de cuenta/orden/repartidor y modo, sin añadir cuerpos o motivos.
La lista del catálogo muestra solo la referencia de orden y verificabilidad.
Se acota a cien entradas; claves desconocidas o exceso bloquean comandos de
forma conservadora y se conservan para revisión.

Cloud continúa fallando al arrancar. El trabajo se prepara y verifica con
GitHub/CI; no se afirman pruebas locales nuevas, sincronización del checkout
ni lectura/hash independiente de ZIP de artefactos. El historial y los
respaldos locales no se modifican. Preparación productiva: 23/35 (66%);
siguen pendientes aceptación humana, infraestructura definitiva y proveedores.
