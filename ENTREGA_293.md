# Entrega 293: consulta completa de zonas

## Problemas atendidos

La gestión habitual presenta hasta cien zonas, con búsqueda local. No permite
consultar el total completo desde esa vista. El endpoint histórico calculaba
repartidores y órdenes con dos consultas adicionales por zona: hasta 1001
sentencias al pedir quinientas. Sus métricas reconocen vínculos por ID, nombre o
código, y pueden contar la misma persona en varias zonas. No son un censo de
personas únicas, disponibilidad física ni capacidad.

## Cambios

- GET `/api/v1/zones/directory`, exclusivamente Gerente/Superadmin: filtros
  `active`, `priority`, búsqueda literal de nombre/código, `limit` entre 1 y 100
  y `offset` entre 0 y 2147483647. Nombres desconocidos/repetidos se rechazan sin
  reflejar la entrada. Mantiene la validación tipada y autenticación existentes.
- Una sola sentencia PostgreSQL obtiene totales completos, página y métricas de
  vínculos directos. `metric_scope=direct_zone_id` es explícito: excluye referencias
  históricas textuales. Actividad y prioridad son independientes. Centro válido
  significa coordenadas presentes y dentro de rango; no acredita cobertura.
- Orden por prioridad, nombre e ID. Los empates son deterministas. Cada petición
  tiene su propio snapshot; no se promete congelación entre páginas, ni exportación
  de todas las filas. Una página más allá del final conserva los totales y permite
  consultar desde el inicio.
- La lista histórica conserva respuesta, permisos (incluido Operador), búsquedas
  y métricas. Hace una lectura de zonas y otra de métricas de toda la página, o
  solo una si está vacía. La segunda usa valores parametrizados con las mismas
  mayúsculas Python del código anterior, incluidos casos Unicode como `straße`.
  No se sustituye esa regla por `upper` de PostgreSQL. Sus dos lecturas no se
  presentan como un único snapshot de metadatos y métricas.
- `/manager/fleet/zones/directory` y acceso desde la gestión actual: filtros
  explícitos, tarjetas coloridas, página de cincuenta zonas y enlaces a fichas.
  Las filas distinguen vínculos directos de las métricas históricas de las fichas.
- Cancelación, límite de treinta segundos, bloqueo de doble lectura y retirada
  de respuestas tardías por filtro, sesión o desmontaje. Errores privados en modal
  central y avisos inferiores derechos; no hay reintentos automáticos.
- Resúmenes JSON/CSV de la consulta validada, sin nombres, códigos, identidades,
  valores de búsqueda, coordenadas ni importes. Incluyen totales y alcance de la
  página; no se hacen lecturas adicionales para descargar y no acreditan aceptación.

No hay cambios de modelos, migraciones, dependencias ni reglas monetarias. Se
conservan todas las rutas anteriores; el contrato OpenAPI añade un GET y cuatro
esquemas. El inventario completo de rutas, esquemas y dependencias anteriores se
contrasta independientemente y la nueva superficie queda fijada en un delta exacto.
Altas, tarifas, metadatos, eliminaciones y comprobantes mantienen sus protocolos.

## Verificación

La integración exige el CI completo aprobado y el árbol de main igual al probado.
El preflight nuevo ejecuta trece contratos portables y dieciséis casos con
PostgreSQL real, sin omisiones: 507 zonas navegables; filtros completos/literales;
página vacía; límites; datos privados; permisos; una sentencia para el directorio;
dos para la lista histórica; coincidencias originales sin duplicación y Unicode.
Las dos nuevas suites frontend cubren contratos, señal de cancelación, paginación,
retiro de exportaciones, errores, timeout, respuestas tardías y pérdida de sesión.

Se agregan 36 comprobaciones sintéticas (ambos roles, 320/390/1280 px) y un
escenario real de 13 comprobaciones. El ensayo real crea 51 zonas desechables,
las retira y compara las treinta tablas originales, incluidos ambos historiales
de vehículos. Conserva todos los recorridos existentes y amplía el resumen de CI
a 46 escenarios. La restauración sigue comprobando las tablas y documentos
originales. Las pruebas locales no certifican capacidad productiva ni aceptación.

Publicación 292 verificada antes de integrar: pipeline 51716762174, diecisiete
trabajos aprobados, digests de dos ZIP e imágenes contrastados, cachés e inventarios
AMD64/ARM64 comprobados. La publicación propia de imágenes 293 se verifica por
separado después de integrar; no debe confundirse con aprobar el CI del PR.

## Sincronización del ensayo de informes

El primer CI detectó una carrera en el ensayo real de informes del tablero:
el DOM podía estar visible antes de que un callback terminara de leer el cuerpo
HTTP y añadiera su snapshot. Los ensayos JSON y CSV esperan ahora la respuesta GET del rol y
período exactos, verifica HTTP200 y lee su JSON antes de comparar el informe.
Se conservan los seis archivos, tres roles, ambos períodos, controles móviles,
validación exacta del contenido y comparación de las tablas originales.
Los registros y artefactos del intento fallido se conservan; la integración exige
un CI completo nuevo sobre el SHA corregido.

El intento siguiente falló al preparar paquetes de sistema del navegador antes
de iniciar el laboratorio. El instalador registra ahora una categoría fija de
fallo (terminal, transitorio, salida desconocida o timeout), sin copiar la salida
cruda del comando. Conserva su presupuesto, comandos y límites de reintento; cuatro
regresiones comprueban privacidad, límites de salida y que un comando agotado no
deja procesos hijos activos antes de otro intento de preparación. Se cierra solo
el grupo del comando iniciado por el instalador; no se reintentan pruebas de
aplicación.

## Límites pendientes

Persisten los trece criterios externos de aceptación, dispositivos habituales,
conciliación real, secretos/TLS, infraestructura, carga representativa, recuperación
productiva y proveedores. Sin servidor definitivo no se certifican SLO ni RPO/RTO.
Preparación productiva: 22 de 35 criterios (63%). Ver AVANCE_293.md.
