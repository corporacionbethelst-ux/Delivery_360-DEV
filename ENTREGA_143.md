# Entrega 143 — catálogo de órdenes y exportación con alcance verificable

La página `/manager/operations/orders` utiliza `GET /api/v1/orders/page`.
Carga únicamente la página solicitada y muestra el total informado por el
servidor. Primera, Anterior, Siguiente y Última permiten recorrer también
resultados posteriores a la orden 1.000; el tamaño admite 20, 50 o 100 tarjetas.
Una página vacía fuera de rango ofrece volver al inicio.

Los filtros de estado, repartidor y búsqueda se aplican con **Consultar filtros**.
Escribir no dispara solicitudes. Mientras existan cambios sin consultar,
se bloquean navegación, exportación y acciones sobre las órdenes para evitar
actuar con filtros distintos de los resultados visibles. Consultar filtros o
cambiar tamaño reinicia el offset. Las lecturas fallidas conservan las tarjetas
anteriores como datos pendientes de verificar, con operaciones bloqueadas.
Una denegación 401/403 retira el listado y sus propuestas de acción.

## Búsqueda compartida y permisos

La API de página admite `search` de hasta 200 caracteres, por ID, referencia,
cliente, dirección de entrega o nombre del repartidor asignado. Busca subcadenas
sin distinguir mayúsculas; `%`, `_`, `!` y barra inversa se interpretan literalmente.
No elimina acentos. El servidor combina la búsqueda con los otros filtros antes
de contar y paginar. Rechaza filtros desconocidos; no se ignoran silenciosamente.

La API nueva `GET /api/v1/orders/export-snapshot` admite los mismos filtros,
sin offset ni límite enviados por el cliente. Página y exportación están
restringidas a Gerente, Superadmin y Operador. Se conserva el acceso anterior
a `GET /orders`, incluido el ámbito del repartidor y el lector de Auditor.
El contrato OpenAPI histórico se comprueba con un delta puntual.

## Dos exportaciones explícitas

- **Exportar página** descarga exclusivamente las filas de la página confirmada.
  No realiza otra lectura y conserva el total, offset y tamaño consultados.
- **Exportar consulta** obtiene todos los resultados filtrados mediante una
  nueva lectura del servidor, hasta 1.000 órdenes. El total y las filas se
  resuelven en una sentencia SQL. Si supera el límite, responde 409 y la pantalla
  pide acotar filtros o exportar la página; no descarga un archivo parcial.

Cada CSV añade alcance, filas exportadas, total consultado y filtros. Conserva
los precios decimales versionados, revisión, fechas de Caracas y referencias
contradictorias para revisión. Un histórico sin precio exacto queda señalado;
no se reconstruyen importes desde valores antiguos. Se conserva la protección
contra fórmulas de hojas de cálculo. Nombres y vehículos proceden de la propia
respuesta de órdenes, sin mezclar catálogos auxiliares de otro momento.

La exportación completa puede diferir de una página leída antes porque consulta
el estado actual. No existe una instantánea mantenida entre peticiones ni entre
páginas. Las respuestas tardías tras desmontar la pantalla o cambiar credenciales
no generan archivos; un doble clic no duplica solicitudes. Los controles de
consulta permanecen bloqueados mientras se confirma una operación de negocio.

## Validación y límites

Las pruebas cubren paginación posterior a 1.000 filas, búsqueda literal,
combinación de filtros, límite exacto de exportación y rechazo del exceso en
PostgreSQL desechable; contratos HTTP, sesión, errores, CSV y recorridos Chromium
con controles móviles de 320/390 px. La geometría verifica también texto e
iconos dentro del botón, incluidos los controles deshabilitados, para detectar
rótulos que sobresalen aunque su caja permanezca dentro de la pantalla. CI ejecuta primero los contratos y consultas
PostgreSQL de este bloque, además de la suite completa y los recorridos existentes.
La publicación exige revisar el resultado y los artefactos de la fuente exacta.

No hay migraciones, cambios de modelos, índices ni dependencias nuevas. Se
conservan asignación, OTP, cancelación, precios y comprobantes anteriores.
La búsqueda por subcadena y el conteo requieren validar capacidad con datos y
carga representativos antes de producción. Las pruebas locales y de CI no
sustituyen esa validación, la aceptación del usuario ni el entorno productivo.

El ensayo de restauración consulta por ID la orden respaldada y comprueba su
identidad y los metadatos de la página del servidor sobre las copias reales.
No supone que esa orden esté entre las primeras 20 filas. Los contratos de esta
comprobación rechazan otro origen, otro endpoint o una página incompleta.
