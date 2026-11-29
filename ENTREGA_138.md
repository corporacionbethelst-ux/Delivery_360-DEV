# Entrega 138 — entregas operativas, detalle privado y aceptación ampliada

Se cierran varios frentes relacionados de lectura operativa, sin cambiar contratos de datos, migraciones, estados de entrega, OTP,
asignaciones, precios o libros financieros.

## Catálogo del operador y componente compartido

El operador sustituye la lectura limitada a los primeros 100 registros por
`GET /deliveries/page`, con límites, offsets y total comprobados. Comparte el
catálogo de gerencia y sus filtros reales de estado, asignación y repartidor.
La búsqueda de texto se identifica como local a la página confirmada. No se
presenta una ventana incompleta como todo el historial ni se filtra «hoy» por la
zona horaria del dispositivo. Los filtros de fecha anteriores, aplicados solo
a esas primeras filas, se retiran; no se inventa filtrado temporal del servidor.

La ruta paginada admite ahora también OPERADOR, alineada con su acceso previo a
la lectura general y al detalle. Gerente/Superadmin conservan su acceso; Cliente,
Auditor y Repartidor siguen excluidos. Se revalida la cuenta activa y el rol en
cada consulta. No se concede ninguna escritura ni se cambia otro endpoint.
Los contratos históricos conservan sus hashes, revisando explícitamente solo
esta adición de rol. Pruebas HTTP locales y PostgreSQL real comprueban roles,
cuentas inactivas, páginas/filtros equivalentes y ausencia de escrituras.

Gerencia mantiene el enlace a la orden; el operador enlaza el ID real de entrega.
Las respuestas tardías, páginas solapadas y metadatos contradictorios conservan
las garantías de validación existentes. Un fallo transitorio retiene la última
página confirmada; un 401/403 la retira, también en gerencia. La recuperación es
una consulta explícita. El error y los filtros inválidos abren un modal central.

## Detalle verificado del operador

Un lector privado comprueba la identidad de entrega, orden y repartidor antes de
mostrar datos. Consume campos canónicos del backend y conserva cero, ausencia,
SLA false y estados desconocidos sin sustituirlos por hechos distintos. No mezcla
objetos anidados o alias antiguos de direcciones ni convierte importes numéricos
de compatibilidad en precios. El precio continúa siendo la lectura independiente
exacta de la orden vinculada, con su comprobación entrega/orden y reintento propio.
Un error de precio no impide consultar la operación.

El detalle ofrece actualización y reintento. Ante un fallo transitorio conserva
la última lectura señalada; un 401/403 retira el detalle y su componente de precio.
Un fallo inicial no se anuncia como entrega inexistente. El límite de sesión
remonta el contenido al cambiar cuenta, rol, credenciales o identificador, y el
servicio descarta resultados de una sesión anterior.

Las fechas se normalizan como UTC cuando el backend no incluye zona, se validan
y se muestran en America/Caracas. Una fecha imposible se presenta ausente. La
duración cero y un SLA incumplido se conservan. Coordenadas numéricas completas,
finitas y dentro de rango permiten abrir la última ubicación informada, incluidos
0,0; un par incompleto o inválido no genera enlace. Se informa su fecha disponible
sin afirmar que representa posición actual. No se incorporan datos de contacto
que la respuesta canónica no proporciona, ni acciones nuevas de escritura.

## Presentación y validación

Cabeceras con degradados azul/cian, tarjetas con acentos verdes y violetas,
identidades legibles y controles adaptables conservan la estética profesional.
La tabla desplaza solo su contenedor. Chromium verifica escritorio y móviles,
modal central, recuperación de errores y fechas Caracas en dispositivo Tokio.

CI conserva los recorridos anteriores y añade el catálogo/detalle del operador
con API sintética sobre páginas de producción. Un recorrido nuevo con sesiones
reales de Operador y Gerente consulta catálogo y detalle de datos existentes,
comprueba las identidades contra la API y botones a 320/390 px. No crea fixtures
ni permite mutaciones de negocio; compara 25 tablas protegidas antes/después.

No acredita proveedores externos, capacidad productiva o aceptación del usuario.
Siguen pendientes los requisitos de PRODUCCION_PENDIENTES.md. Esta entrega no
requiere migración nueva ni despliega la aplicación.
