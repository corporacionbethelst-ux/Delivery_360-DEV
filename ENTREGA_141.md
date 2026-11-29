# Entrega 141 — catálogo gerencial, precios exactos y CSV trazable

El catálogo de gerencia presenta páginas locales de 20, 50 o 100 órdenes sin
alterar las acciones operativas, OTP, revisión de asignaciones contradictorias,
cancelación o permisos existentes. La búsqueda y los filtros operan sobre todas
las órdenes cargadas; cambiar filtros o tamaño vuelve a la primera página.
Se incorpora el estado EN_RECOLECCION al selector. La consulta y sus filtros
se describen expresamente para distinguir la página visible del resultado cargado.

La consulta anterior ya recorría páginas HTTP de 100: no se limitaba a los primeros
100 registros. Conserva diez páginas como máximo y rechaza el resultado entero
si no confirma el final o una página posterior falla. La nueva paginación visual
no elimina ese límite, no añade filtros del servidor y no promete un snapshot
estable entre peticiones. Para catálogos mayores sigue pendiente una lectura
paginada del servidor con filtros y contratos explícitos.

## Dinero y fechas

Las tarjetas reutilizan la lectura de precio versionado en USD y su revisión.
Los importes Float de compatibilidad dejan de mostrarse como precio confirmado.
Un histórico sin precio versionado queda señalado; cero conserva su valor.
El precio no acredita cobro, deuda, ganancia ni importe de devolución.

El CSV comprende todos los resultados filtrados cargados, no sólo la página
visible. Incluye estado del precio, moneda, revisión, subtotal, envío y total
como cadenas decimales exactas. Los históricos mantienen filas y referencias,
con las columnas monetarias vacías y un estado explícito; no se retira la fila
ni se infiere USD desde una cifra antigua. Se conservan las referencias originales
de asignaciones contradictorias y el escape de fórmulas del serializador CSV.

El esquema CSV cambia: desaparece la columna ambigua Total y se incorporan
Estado_precio, Moneda_precio, Revision_precio, Subtotal_precio, Envio_precio,
Total_precio, Fecha_registrada, Fecha_Caracas, Zona_horaria y Alcance. Los
consumidores externos deben revisar sus importaciones. No hay migración de datos.

Las fechas se presentan en America/Caracas; los timestamps API sin offset se
interpretan como UTC conforme al contrato actual. Fechas de calendario inválidas
no se normalizan a otro día ni se exportan como instantes confirmados.

## Errores y privacidad

Un error de lectura se presenta en modal central con mensaje fijo y código HTTP
cuando es válido. El cuerpo del servidor y los mensajes arbitrarios de excepción
no se copian a la pantalla. Los fallos auxiliares conservan órdenes disponibles
y su reintento independiente del resultado operativo.

Una lectura de órdenes denegada con 401/403 retira órdenes, OTP y diálogos
privados. Un fallo transitorio permite revisar la lectura anterior con aviso
explícito y bloquea exportación y cambios hasta recuperar la consulta. El cambio
de cuenta, rol o credenciales conserva la retirada de respuestas tardías ya
existente. Las reglas de mutación y sus errores específicos permanecen intactos.

## Verificación y alcance

Pruebas de contratos e interfaz comprueban adquisición de 201 registros,
paginación visual, filtros, CSV completo, decimales y revisiones, cero/ausencia,
fechas de Caracas, errores seguros, retirada privada y recuperación sin escrituras.
Chromium sobre páginas de producción y API explícitamente simulada verifica la
descarga real del CSV, controles 320/390 y los mismos estados de lectura.

El recorrido existente del laboratorio mantiene la inyección de una contradicción
sólo en la respuesta HTTP, sin modificar PostgreSQL. Amplía las comprobaciones de
CSV exacto y navegación móvil y compara las 25 tablas originales protegidas.
No se confunde esa respuesta modificada con una anomalía creada en la base.
Las demás pruebas de API real, moneda, cobros, devoluciones, turnos y restauración
se conservan en CI. La publicación exige CI completo y revisión de artefactos del
commit exacto; este documento describe el alcance que deben verificar.

Backend, permisos, endpoints y migraciones no cambian. Continúan los requisitos
de aceptación, capacidad, infraestructura y proveedores de PRODUCCION_PENDIENTES.md.
