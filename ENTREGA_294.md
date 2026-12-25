# Entrega 294: cargas acotadas y aislamiento de sesión en flota

## Problema y comportamiento

Los directorios completos ya admitían cancelación, pero las gestiones habituales
seguían esperando sus cargas sin un plazo total propio. Vehículos tampoco tenía
la frontera por cuenta de las otras dos gestiones. La entrega extiende lecturas
cancelables a repartidores, vehículos y zonas sin cambiar rutas ni respuestas del
backend, modelos, migraciones o dependencias.

Cada carga tiene una señal AbortSignal, una sola espera total de 30 segundos y
cancelación explícita. Retirar una carga libera su interfaz aunque el transporte
no termine. Una respuesta o finalización antigua no sustituye datos confirmados ni
libera la carga que la reemplazó. No se reintentan consultas automáticamente.
Cancelar la primera carga se presenta como consulta no confirmada, sin inventar
un resultado vacío. Un vacío solo se informa después de una respuesta válida.
La búsqueda de vehículos conserva su demora de 350 ms y reemplaza solo su propia
lectura anterior. Las altas, ediciones, bajas y comprobantes conservan sus
protocolos y requieren sus confirmaciones originales.

## Catálogo y tarifas independientes

En zonas el plazo cubre catálogo y lote posterior de tarifas, sin empezar otros
30 segundos para el lote. Si la lista ya llegó y las tarifas fallan, vencen o se
cancelan, se conserva la lista operativa y se indica que no se confirmaron las
tarifas. No se inventan ceros USD ni se deduce una tarifa desde valores históricos.
Los errores de plazo operativo usan el modal central; cancelar informa en la
esquina inferior derecha. Se mantienen los avisos de lectura anteriores.

## Sesión y permisos

El control está ligado a la generación de credenciales de su montaje. Un cambio
de credenciales retira el transporte inmediatamente; la frontera por cuenta
remonta la vista y descarta sus datos privados. Se observa storage, foco y vuelta
a primer plano. La retirada de acceso activa el cierre de sesión existente; no
se permite que una respuesta anterior vuelva a publicar una lista privada.

Vehículos utiliza ManagerPageBoundary, igual que zonas y repartidores. Operador
conserva lectura, pero no recibe controles de registro, edición, baja ni enlaces
a inventario y comprobantes reservados a Gerente/Superadmin. La autorización del
servidor se conserva: ocultar botones no reemplaza los permisos de la API.
Los catálogos mantienen sus límites y filtros originales; no se presentan como
una foto completa ni como datos congelados entre peticiones.

## Verificación y conservación

Se agregan pruebas focalizadas de cancelación, plazo total, reemplazo, sesión,
transporte que no responde y señal compartida de tarifas. Los casos anteriores
de creación y baja se conservan; dos fixtures se adaptan al parámetro opcional de
señal y a la sesión ahora requerida en vehículos, sin retirar sus comprobaciones.

Un ensayo adicional recorre tres roles, tres pantallas y anchos de 320/1280 px:
96 comprobaciones y 36 capturas. El navegador simula el paso del reloj para el
plazo; no certifica tiempos de respuesta ni capacidad del servidor. Otro ensayo
usa la API real, añade 49 comprobaciones y 18 capturas, con nueve contextos
y tres cuentas de rol. Reutiliza solo sus credenciales verificadas y respeta
las ventanas existentes de autenticación y lectura, sin elevar límites ni
reintentar inicios de sesión. Compara las 30 tablas
originales protegidas e historiales de vehículos y no crea fixtures de negocio.
Se añade un escenario a CI y se mantienen todos los comandos anteriores.
Los resultados efectivos y revisiones aprobadas se publican en el PR de entrega.

## Arranque determinista del ensayo

El navegador espera la primera solicitud del catálogo antes de comprobar su
visibilidad. El reloj simulado se instala después del arranque y de las lecturas
normales, solo para el caso de vencimiento. No altera el montaje inicial de React.
Se mantienen los plazos configurados, todas las comprobaciones y los límites de CI;
no se reintentan escenarios. Ante un fallo se conserva una captura y un estado
mínimo de visibilidad, sin tokens, almacenamiento ni cuerpos de respuesta.
El código de aplicación se conserva durante este ajuste del ensayo.

## Encabezados con acciones extensas

Las tres gestiones acotan el ancho del grupo de acciones en escritorio y permiten
que sus botones salten de línea. El encabezado conserva espacio legible para el
título y la descripción incluso con consulta pendiente, directorio y registro.
Se mantiene el componente compartido y todos sus controles. El ensayo exige un
título de al menos 120 px y que cancelar no lo invada, además de la visibilidad y
la ausencia de desplazamiento horizontal en móvil y escritorio.

## Pendientes productivos

La publicación 293 se contrasta por separado antes de integrar la 294. El CI del
PR y la publicación posterior de sus imágenes son verificaciones distintas.
Siguen los trece cierres externos de AVANCE_294.md: aceptación, dispositivos,
conciliación real, secretos/TLS, infraestructura, carga representativa,
recuperación definitiva y homologación de proveedores. No se certifican SLO,
RPO/RTO ni aceptación humana a partir de estas pruebas automáticas.
