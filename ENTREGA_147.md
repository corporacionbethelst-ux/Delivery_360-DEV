# Entrega 147 — lecturas operativas y objetivos locales de latencia

El ensayo local anterior solo medía el listado de órdenes compatible, zonas y
configuración. Una respuesta HTTP 200 con metadatos paginados incorrectos podía
contarse como una lectura satisfactoria. Esta entrega añade un perfil que consulta
las páginas utilizadas por los catálogos actuales y comprueba sus resultados antes
de incorporarlos a las métricas de éxito.

## Perfiles y resultados

`baseline` conserva las tres rutas anteriores y sus 19 tablas protegidas.
`operational-pages` consulta exclusivamente por GET:

- `/api/v1/orders/page?limit=20&offset=0`;
- `/api/v1/deliveries/page?limit=20&offset=0`;
- `/api/v1/zones`.

El nuevo perfil valida total, límite, offset, identidades UUID y ausencia de IDs
duplicados. Órdenes debe devolver el número de filas de su lectura SQL coherente.
Entregas conserva su contrato de conteo y filas en consultas separadas: el ensayo
no le atribuye una instantánea. Un 200 con página inválida se registra como fallo
`invalid_page`, sin guardar su contenido.

El perfil operativo exige las 26 tablas protegidas y compara sus huellas antes
y después, incluidos turnos, notificaciones y ambos libros de comprobantes.
No cambia órdenes, entregas, saldos, preferencias ni comprobantes. La autenticación
de preparación sí puede modificar metadatos de acceso, fuera de esas tablas.

Los informes pasan a versión 2 y añaden perfil, rutas, muestras por etapa, concurrencia
y objetivo de latencia. Se mantienen los campos de métricas anteriores. El ritmo
por endpoint usa el tiempo de toda la etapa, indicado expresamente; no representa
un ensayo aislado de ese endpoint. Las latencias incluyen transporte, lectura JSON
y comprobación de página; excluyen login, preparación y huellas de datos.

## Ejecución en el laboratorio marcado

Con el laboratorio aislado ya inicializado y en marcha:

```bash
python scripts/local_read_benchmark.py --profile operational-pages --wait-request-window --output /tmp/delivery360-operational-pages.json
```

Por defecto son 12 muestras por etapa, repartidas entre tres rutas, primero con
un lector y después con cuatro: 24 lecturas. `--samples` admite de 3 a 24,
múltiplos de tres; `--workers`, de 2 a 4. El máximo es de 48 lecturas por ejecución.
El destino sigue siendo exclusivamente la API loopback identificada por proyecto,
contenedor, puerto y marcador de base de datos del laboratorio. No admite URL ni
rutas arbitrarias, redirecciones, proxies o escrituras de negocio. El informe
privado no sobrescribe archivos existentes ni contiene tokens o cuerpos de datos.

`--max-p95-ms` permite exigir un entero de 1 a 60000 ms, solo cuando se haya fijado
un objetivo para ese ensayo. Se aplica al p95 de muestras satisfactorias **de cada
endpoint en cada etapa**; la igualdad cumple el límite. Cualquier fallo HTTP,
transporte, JSON/página o cambio de datos hace fallar el ensayo, aunque la latencia
cumpla. Las infracciones quedan en el informe y el proceso termina con error.
Sin esta opción se informa la latencia sin inventar un objetivo. Los parámetros
inválidos se rechazan antes de acceder a Docker o esperar la ventana de peticiones.

CI ejecuta ambos perfiles, separados por la espera de ventana de peticiones ya
existente, y conserva ambos informes en el artefacto funcional. Después restaura
el respaldo y comprueba la aplicación y el comprobante de creación poblado.

## Alcance y pendientes

Las muestras son pequeñas: con los valores predeterminados hay cuatro por endpoint
y etapa, por lo que p95/p99 son su máximo. No permiten inferir carga sostenida,
usuarios simultáneos, disponibilidad, un SLA ni capacidad de producción. No se
desactiva el limitador de peticiones ni se amplían estos ensayos contra datos de
trabajo. Siguen pendientes volumen representativo, hardware y objetivos acordados,
aceptación del usuario, infraestructura y proveedores externos.

No cambia código de aplicación, frontend, esquema, dependencias ni reglas de negocio.
Las guías de pruebas y rendimiento se actualizan: las entregas publicadas se
prueban desde `main` actualizado, sin remitir a la rama histórica de devoluciones
ni sobrescribir cambios locales para resolver una divergencia.
Las pruebas añaden casos de páginas incorrectas, límites, fallos y conservación de
datos. Se mantienen las regresiones completas de API, interfaz y restauración.
