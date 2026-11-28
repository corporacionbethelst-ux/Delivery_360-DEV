# Delivery360 — entrega 134

## Mapas operativos con posiciones verificables

Las rutas `/manager/operations/live-map` y `/operator/live-map` comparten ahora
el visor Leaflet/OpenStreetMap y las mismas lecturas de repartidores, órdenes y
seguimiento. El mapa del operador sustituye la pantalla de ejemplo y la consulta
con estado inglés `ACTIVE`, incompatible con el catálogo operativo.

Se retira el botón que modificaba coordenadas operativas mediante movimiento
aleatorio. La antigua opción `google_maps` ya no selecciona un fondo de demostración.
El componente de compatibilidad LiveTrackingMap conserva su interfaz pero representa
las coordenadas recibidas con el visor geográfico real. Esta entrega no implementa
Google Maps ni homologa un proveedor cartográfico externo.

Cada posición conserva sus coordenadas y fecha de observación completa, mostrada
en America/Caracas. Una fecha ausente se identifica como no disponible; no se
sustituye por la hora de apertura. El transporte conectado no acredita GPS reciente.
La cámara vacía usa Caracas como referencia inicial, sin crear un marcador ficticio.
Se mantiene la regla temporal existente: una consulta antigua no desplaza un punto
más reciente recibido por seguimiento.

Los indicadores explican su alcance: repartidores representables, destinos activos
del catálogo de órdenes consultado en páginas de 50 y repartidores en línea sin coordenadas
válidas en el catálogo REST. No representan totales globales de todas las órdenes.
Se conserva la paginación limitada y validación canónica del catálogo existente:
la lectura completa admite hasta diez páginas y falla si alcanza el límite sin
confirmar su final, evitando publicar un catálogo truncado.

## Acceso, recuperación y presentación

Solo cuentas verificadas activas de Superadmin, Gerente y Operador montan el mapa.
Generación de credenciales, revisión de sesión, usuario y rol delimitan el estado;
el cambio de identidad desmonta filtros, posiciones y visor. Una acción antigua
comprueba las credenciales antes de consultar o abrir el teléfono. El teléfono usa
el validador existente y requiere una acción explícita del usuario.

Antes de la primera consulta completa no se muestran posiciones incrementales.
Un error transitorio conserva el último snapshot; una denegación de permisos
oculta datos REST y del canal hasta completar una nueva consulta autorizada.
Los errores se presentan en modal central sin detalles privados. Una repetición
automática del mismo error no vuelve a abrir un modal descartado; una recuperación
permite avisar de un fallo posterior. No hay escrituras de órdenes, GPS o estado.

Encabezado celeste/índigo/violeta, tarjetas de alcance y filtros compartidos por
lista y marcadores. En móvil el mapa y la lista ocupan secciones separadas;
en escritorio aparecen en columnas. Las capas cartográficas quedan contenidas
para evitar que tapen el menú o los diálogos. Se retiran los callbacks pendientes
del encuadre al desmontar el visor.

## Validación mantenida

Pruebas de sesión, cronología, permisos, recuperación, filtros, fechas y encuadre,
incluidas coordenadas cero y desmontaje. Chromium sintético verifica ambos roles,
marcadores Leaflet reales, diseño en 320/390px y errores centrales con restauración.
El laboratorio aislado añade el mismo recorrido con autenticación y API reales:
crea exclusivamente un repartidor desechable sin conexión, lee su GPS conservado
y retira sus filas al terminar. Compara las tablas protegidas originales, incluidas
ubicaciones de repartidores, preferencias e historial de avisos. El tráfico de
negocio del navegador es de solo lectura; únicamente login/refresh están permitidos.

Ambos ensayos usan teselas de prueba identificadas para ser reproducibles sin
contactar OpenStreetMap. No acreditan disponibilidad, capacidad ni condiciones de
uso de su servicio público. CI conserva los demás recorridos, contratos, seguridad,
benchmark de lecturas y restauración aislada. La integración en main requiere
CI completo del commit exacto y revisión de los artefactos reales.

Continúan pendientes aceptación del usuario, recorridos restantes, dispositivos
reales y conectividad, requisitos/capacidad del proveedor cartográfico, staging,
infraestructura, RPO/RTO e integraciones externas ya registradas. No hay despliegue,
migraciones, cambios monetarios ni nuevas dependencias en esta entrega.

La revisión de CI también corrige el selector de error del ensayo real del libro
de cobros: exige el mensaje exacto del reporte, sin asumir contenedores main anidados,
evitando confundirlo
con el anunciador de rutas accesible de Next. Se mantienen las comprobaciones
de error visible, CSV deshabilitado, datos anteriores ocultos e historial intacto.
