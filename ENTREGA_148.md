# Entrega 148 — catálogo del Operador con páginas del servidor

El catálogo `/operator/orders` utilizaba el lector compatible de hasta diez
páginas de 200 órdenes, seguido de búsqueda y paginación en memoria. El lector
rechazaba consultas cuya completitud no podía verificar; no devolvía una lista
truncada. Una asignación contradictoria también podía impedir cargar el catálogo.

La pantalla utiliza ahora `GET /orders/page`, ya autorizado para Operador,
Gerente y Superadmin. Cada lectura valida total, offset, límite, filas, identidad,
precio y referencias operativas mediante el servicio compartido. Conserva una
sola página y puede navegar por conjuntos mayores sin descargar todo el catálogo.
No modifica permisos, contratos compatibles, modelos, migraciones ni dependencias.

## Consulta y recuperación

Búsqueda, estado y tamaño se aplican al pulsar **Consultar filtros**. Los borradores
no cambian las filas ni el alcance de la última consulta confirmada. La búsqueda
incluye ID, referencia, cliente y dirección según el contrato del servidor. Se
conservan los tamaños 20/40/50/100 y se incluyen todos los estados operativos.

La actualización conserva los filtros de la página verificada; **Reintentar**
repite la consulta que falló. Un fallo transitorio mantiene la última página
identificada; un 401/403 retira sus datos y no se presenta como cero resultados.
Los errores se muestran en modal central sin mensajes privados del servidor.

Si el total cambia y deja el offset fuera de rango, se realiza como máximo una
consulta correctiva. No se publica el resultado intermedio como si fuera una
consulta definitiva. Si el conjunto cambia otra vez, se informa la página fuera
de rango y se permite volver al principio. Los IDs repetidos entre páginas
adyacentes de la misma consulta provocan revisión sin reemplazar la página previa.
Esto no crea una instantánea estable entre peticiones.

Las respuestas y acciones quedan vinculadas al montaje y a la generación de
credenciales original. Una acción retirada no puede iniciar una consulta con
credenciales posteriores; una respuesta antigua no sustituye ni borra una más
reciente. No hay escrituras de negocio en este catálogo.

## Presentación y precios

El diseño mantiene el encabezado azul/cian y añade tarjetas adaptables con
columnas en escritorio. Los controles tienen etiquetas completas y nombres
accesibles. Las referencias de asignación contradictorias aparecen para revisión;
no se reparan ni se inventan vínculos. El detalle conserva la ruta canónica.

Los importes siguen procediendo del precio versionado USD, con revisión y
exclusión explícita de precios históricos no verificables. Las fechas se muestran
en Caracas, independientemente de la zona horaria del dispositivo. Un precio
registrado no acredita cobro ni saldo pendiente.

El resumen de Nueva Orden deja de utilizar posición fija en móvil y conserva
`sticky` en escritorio, donde existe la columna lateral. El recorrido real de
precios comprueba la visibilidad y el punto de impacto del total móvil y captura
el viewport tras dos ciclos de pintado, sin unir un documento desplazable. La
captura se revisa como evidencia; no se modifica la imagen para ocultar defectos.

## Verificación y límites

Las pruebas cubren más de 2.000 resultados, búsqueda explícita, paginación,
respuestas 200 inválidas, estados, precios, sesiones, respuestas tardías y
recuperación acotada. Chromium comprueba la pantalla de producción con API
expresamente simulada, controles a 320/390 píxeles y ausencia de escrituras.
El laboratorio verifica también el catálogo real del Operador, búsqueda y
navegación al detalle, con PostgreSQL y 26 tablas protegidas sin fixtures nuevos.
Se conservan el ciclo financiero, los comprobantes y la restauración poblada.

Continúan pendientes capacidad representativa, aceptación del usuario e
infraestructura y proveedores de producción. Las páginas del repartidor y otros
consumidores compatibles conservan sus contratos; no se amplía el endpoint de
páginas a nuevos roles ni se añade exportación al Operador.
