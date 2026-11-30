# Entrega 142 — lectura paginada de órdenes en el servidor

La API incorpora `GET /api/v1/orders/page` para Gerente, Superadmin y Operador.
Devuelve `items`, `total`, `limit` y `offset`, con filtros opcionales por estado,
repartidor y asignación. El límite es de 1 a 200 filas; el offset admite de cero
a 2147483647. Una combinación de repartidor y `unassigned=true` responde 400.
Parámetros fuera de rango o mal formados responden 422 antes de consultar órdenes.
Auditor, Cliente y Repartidor no reciben acceso a esta API nueva.

## Total y filas coherentes

El total filtrado y las filas se obtienen en una sola sentencia SQL mediante
dos CTE y un LEFT JOIN. Esto conserva el total cuando no hay filas en el offset
solicitado, sin confundir una página vacía con una consulta de total cero. Los
joins de repartidor, usuario y entrega son de lectura y no inventan entregas.
Los filtros del total y de la página utilizan las mismas condiciones.

La consulta ordena por fecha de creación descendente con nulos al final y luego
por ID descendente. Los empates conservan un orden determinista en un conjunto
sin cambios. La lectura anterior `GET /orders` utiliza el mismo orden y rechaza
límites cero/negativos y offsets negativos o superiores al rango documentado.
Su array, filtros y acceso del repartidor a sus propias órdenes permanecen.
El Auditor conserva su lector anterior; no se modifica su autorización existente.

Una sentencia de PostgreSQL comparte el corte de lectura para total y filas de
esa respuesta. Eso no fija un snapshot entre páginas o peticiones: altas,
cancelaciones, reasignaciones y otros cambios pueden desplazar filas entre
consultas. El cliente debe distinguir cada respuesta y no asumir que la suma de
páginas de momentos distintos representa una exportación histórica coherente.

## Precios, referencias y cliente

La página reutiliza el serializador actual de órdenes: precios versionados USD,
revisión, históricos sin precio exacto y vínculos originales de asignación y
entrega. Una referencia contradictoria se conserva para revisión, sin repararla
silenciosamente ni convertir una lectura en autorización para escribir.

Se incorpora `readOrderCatalogPage` como cliente validado: una sola página con
metadatos comprobados, filtros verificados, rechazo de filas parciales/duplicadas
y vínculos incorrectos, precios exactos y aislamiento de credenciales. Un total
mayor que la página no se presenta como catálogo completo. Un fallo HTTP no se
convierte en una página vacía normal.

Esta entrega prepara la API y su cliente. La pantalla gerencial sigue usando
la lectura y el CSV de la entrega 141, con su límite de diez páginas de 100 y
exportación de todos los resultados filtrados cargados. No se cambia todavía
ese contrato de interfaz ni se anuncia que su límite haya desaparecido. La
migración visual y el alcance de exportación son el siguiente bloque.

## Verificación

Las pruebas HTTP comprueban permisos antes de las consultas y límites de ambas
rutas. PostgreSQL comprueba empates, fechas nulas, página vacía, filtros, precios,
históricos, referencias contradictorias, lectura anterior y ámbito del repartidor.
Un caso desechable con 1027 órdenes comprueba la página que comienza en offset
1000 y su total; eso demuestra alcance funcional y no capacidad de producción.

El cliente se prueba con precios exactos y cero, históricos, filtros, total
grande, cambios de credenciales y respuestas incoherentes. El laboratorio añade
lecturas reales de la API nueva para Gerente y Operador, sin escrituras ni fixtures
adicionales, y mantiene los recorridos de interfaz, CSV, turnos y restauración.
Se comparan las 25 tablas protegidas originales. CI debe verificar estos casos
en PostgreSQL real sin omitir las nuevas pruebas antes de integrar.

Sin migración, nuevos índices ni cambios de reglas de asignación, cobro, devolución
u OTP. El conteo y ordenamiento requieren medir capacidad sobre los datos de
operación; continúan los requisitos de PRODUCCION_PENDIENTES.md.
