# Entrega 317: recuperación de cancelaciones en el catálogo de órdenes

El catálogo de Gerencia incorpora revisión explícita de una cancelación cuya
respuesta se perdió o no cumple el contrato reforzado en la 316. Una nueva
cancelación no se repite automáticamente. Se conserva la estructura de tarjetas
y filtros, con un panel ámbar y un único diálogo central para cada paso.

## Comportamiento

- El acceso al catálogo requiere autenticación y rol SUPERADMIN, GERENTE u
  OPERADOR. Se conserva el uso operativo del operador; solo Gerencia y
  Superadmin reciben controles para cancelar.
- Antes de PATCH se conserva y verifica en sessionStorage un recordatorio
  separado por cuenta, orden y pestaña. Contiene únicamente versión y nonce
  aleatorio: no incluye motivo, datos del cliente, tokens ni cuerpos de API.
  Si no puede conservarse no se inicia una nueva cancelación.
- Solo un comprobante válido de la misma sesión, orden, estado CANCELADO y
  motivo permite aceptar el resultado y retirar exactamente ese recordatorio.
  Se reutiliza orderService.cancel; no se modifica el backend.
- Una respuesta incierta conserva el borrador en memoria y el recordatorio
  tras recargar. El panel se mantiene aunque la orden desaparezca de la página
  o del filtro. Cancelar, asignar y otros comandos del catálogo sobre esa
  orden permanecen bloqueados mientras esté pendiente.
- Recuperar exige un GET solicitado por el usuario. Un fallo invalida cualquier
  lectura anterior para retirar el aviso. Una lectura válida muestra la versión
  actual y exige una segunda confirmación central para retirar el recordatorio.
  Se compara el nonce leído con el presente antes de borrarlo.
- Un 401/403 vigente en este flujo retira tarjetas, propuestas y datos auxiliares
  privados. La secuencia del catálogo invalida lecturas anteriores pendientes.
  Cambiar cuenta, rol, credenciales o salir de la pantalla invalida sus efectos
  tardíos. El recordatorio incierto no se borra por un resultado de otra sesión.
- Motivos y errores privados no se guardan en el recordatorio ni se imprimen.
  Los avisos usan el diálogo central y las notificaciones informativas usan el
  host ya existente. La nueva composición se comprueba en 320, 390 y 1440 px.

## Pruebas y evidencia

Las pruebas Jest cubren almacenamiento restringido o mal formado, alcance por
cuenta, límites, comparación de nonce, respuesta perdida/contradictoria,
duplicación de clic, retiro explícito, lecturas fallidas, sesión/pantalla/rol,
autorización y comandos bloqueados. Se conservan las verificaciones existentes
del catálogo y del operador. Un ensayo Chromium usa la página de producción
y una API sintética de loopback: permite exactamente un PATCH de cancelación,
simula respuesta perdida y comprueba recuperación, filtros, recarga, denegación
y geometría del diálogo. No escribe en una instalación de negocio.

El cierre del PR registra los resultados efectivos del CI sobre el SHA fuente,
la publicación previa de la 316 y el merge normal en main. No se modifican
presupuestos, cuotas, escenarios ni umbrales del ensayo de capacidad: 50
repartidores, 900 segundos, 15 ciclos y p95 global por endpoint ≤ 1000 ms.

## Límites

Este recordatorio no es un comprobante, idempotencia de servidor, cola,
bloqueo entre dispositivos o pestañas ni mecanismo de recuperación de asignación.
Retirarlo no demuestra que una solicitud anterior falló, no cancela su ejecución
y no atribuye el GET al intento incierto. El usuario revisa explícitamente la
versión actual antes de decidir. La autorización del backend sigue siendo
obligatoria y no se relajan controles de precio, estados, OTP o finanzas.

El almacenamiento desconocido bloquea comandos de forma conservadora. Se
acotan a cien los recordatorios visibles; un exceso o una clave de la cuenta
que no se pueda interpretar bloquea nuevos comandos y conserva los datos.
No hay borrado automático de avisos mal formados ni de otra cuenta.

Cloud no pudo arrancar por el error de consulta de capacidades del ejecutor.
Esta entrega se prepara mediante GitHub, preservando su historia; la revisión
y sincronización del checkout local permanecen pendientes mientras el entorno
no esté disponible. No se afirman verificaciones locales ni hash independiente
de ZIP de artefactos. La preparación productiva sigue en 23/35 (66%) y requiere
aceptación humana, infraestructura definitiva y proveedores.
