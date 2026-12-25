# Entrega 292: filtros de flota explícitos y errores de consulta privados

El inventario completo y el directorio aceptaban nombres de parámetros desconocidos
sin aplicarlos y utilizaban el último valor cuando un parámetro aparecía varias
veces. Ahora ambos endpoints rechazan esos casos con HTTP 422, un mensaje fijo y
cabeceras `Cache-Control: private, no-store` y `Vary` que incluye `Authorization`,
conservando `Origin` cuando lo añade CORS. No se devuelve
el nombre desconocido ni los valores recibidos en esa respuesta nueva.

La validación utiliza los nombres decodificados por el servidor: `search` y
`%73earch` cuentan como el mismo parámetro. Las repeticiones se rechazan incluso
si contienen valores iguales. Un error no consulta el inventario/directorio; las
comprobaciones de autenticación y rol siguen ejecutándose antes del manejador.

Se conservan los filtros válidos existentes, los permisos, cursores, límites,
campos y contratos de respuesta. No hay cambios de modelos, migraciones o paquetes.
La validación anterior de tipos y valores sigue a cargo de FastAPI y de los servicios.
Los parámetros admitidos siguen siendo:

- Inventario: `limit`, `cursor`, `type`, `status`, `search`, `available_only`.
- Directorio: `limit`, `cursor`, `status`, `online`, `account_active`, `search`.

Las pantallas explican un 422 como filtros o paginación no válidos, sin mostrar el
contenido del error del servidor. Retiran los datos y exportaciones anteriores,
conservan los filtros para revisar y requieren una nueva consulta explícita.
Los errores siguen en modal central; los avisos informativos abajo a la derecha.
Se conservan colores, estructura, cancelación y límite de espera de la entrega 291.
Un error tardío de una consulta retirada no puede afectar a una lectura posterior.

Las pruebas nuevas cubren parámetros desconocidos/repetidos/codificados, mensajes
privados, cabeceras, permisos y consultas válidas con ambos roles. El preflight usa
HTTP autenticado y PostgreSQL real. La revisión visual automatizada abarca ambas
pantallas, dos roles y 320/390/1280. Los contratos OpenAPI, rutas y dependencias se
comparan completos con la versión anterior; todos los recorridos previos siguen
siendo obligatorios. Los resultados aprobados se registran en el PR y su CI.

Preparación productiva: 22/35 criterios (63%). Los 13 criterios externos de
aceptación, infraestructura y proveedores requieren evidencia real para cerrarse.
