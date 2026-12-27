## Entrega 302: mezcla acordada con órdenes y worker

Se incorpora el ensayo de 50 repartidores, 15 órdenes y Celery SLA aislado durante
15 minutos. El cierre R3 y el catálogo 23/35 (66%) requieren evidencia válida y
p95 por endpoint de un segundo antes de integrar. R4 y las aceptaciones humanas
siguen pendientes. Los informes históricos se conservan; el recorrido conjunto
descargable reúne 15 casos sin notas privadas. Ver ENTREGA_302.md y AVANCE_302.md.

## Entrega 301: perfil y órdenes sin cargar flota innecesaria

Se acotan las relaciones de lectura sin cambiar la respuesta, dinero ni revisiones.
La página propia usada por el ensayo conserva el alcance derivado de la sesión.
Ver ENTREGA_301.md, CAPACIDAD_LECTURAS_301.md y AVANCE_301.md. Preparación 22/35
(63%); siguen pendientes la mezcla completa con workers y el servidor definitivo.

## Entrega 300: reutilización de conexiones con límite conservado

Se mantienen hasta 30 conexiones entre ráfagas, con el mismo techo anterior;
la primera medición 300 (GPS p95 1.295,763 ms) queda conservada. Se requiere una
nueva medición y toda la regresión antes de integrar. Readiness 22/35 (63%).

## Entrega 300: documentos de GPS con carga acotada

Se leen cuatro campos documentales sin entidades administrativas y se comprueba
un byte sin precarga en el búfer de usuario. La publicación 299 está verificada
(18 trabajos); sus mediciones PR/main variaron y la de main incumplió un segundo.
La medición 300 se revisará íntegra; preparación 22/35 (63%), sin cerrar R3/R4.

## Entrega299: lectura de estado bloqueada y observación de recursos

Una consulta padre FOR UPDATE conserva estado fresco y campos pendientes. Se
observan recursos durante50repartidores/15minutos con el mismo umbral1000ms.
No hay caché de elegibilidad ni protecciones relajadas. Ver ENTREGA_299.md,
CAPACIDAD_RECURSOS_299.md y AVANCE_299.md. Preparación22/35(63%);R3/R4pendientes.

## Entrega 298: referencia de capacidad y ensayo sostenido

Cincuenta repartidores y p95 máximo de un segundo indicados por el usuario;
quince minutos continuos confirmados por el usuario. Ensayo continuo con renovación real de
sesiones, paquetes acotados, revisión independiente y tarjeta de referencia en
aceptación. CI adicional en paralelo; controles anteriores conservados. La medición
puede incumplir la referencia sin certificar producción ni ocultar el resultado.
Ver ENTREGA_298.md, CAPACIDAD_REFERENCIA_298.md y AVANCE_298.md. Preparación22/35(63%):
los trece cierres de responsables e infraestructura continúan pendientes.

## Entrega 297: correo OTP local privado

Canal opcional del laboratorio con TLS verificado, autenticación y buzón en loopback;
ayuda modal para obtener el código autorizado, pruebas de conservación de datos y
auditoría de la imagen fijada. Backend, permisos, moneda y protección OTP conservados.
Ver ENTREGA_297.md, CORREO_LOCAL_297.md y AVANCE_297.md. Preparación 22/35 (63%): siguen
pendientes trece cierres de responsables, proveedores e infraestructura definitiva.

## Entrega 296: validación funcional guiada

Recorrido prioritario de órdenes, OTP, USD/VES y conciliación dentro de los quince
casos existentes. Retirada de la vista privada al faltar credenciales, pruebas de
navegador sin escrituras y comparación de tablas con cuentas reales. Ver
ENTREGA_296.md, VALIDACION_FUNCIONAL_296.md y AVANCE_296.md.
Preparación 22/35 (63%): la aceptación responsable sigue pendiente.

## Entrega 295: encabezados compartidos legibles

Distribución adaptable del título y acciones en OperationsHeader, grupo de acciones
con nombre accesible y regresión de navegador en contenido estrecho sin retirar
los casos anteriores. Backend, dependencias, permisos y escrituras conservados.
Ver ENTREGA_295.md y AVANCE_295.md. Preparación 22/35 (63%): siguen 13 cierres externos.

## Entrega 294: catálogos de flota acotados y sesión aislada

Cancelación y plazo total de 30 segundos en las tres gestiones habituales, señal
compartida con tarifas, conservación de datos operativos confirmados y rechazo
de respuestas tardías. Observación de credenciales entre pestañas/foco, frontera
por cuenta en vehículos y controles de escritura solo para roles autorizados.
Pruebas de componentes, servicios y navegador sintético/real añadidas sin retirar
los recorridos anteriores. Ver ENTREGA_294.md y AVANCE_294.md.
Preparación 22/35 (63%): persisten los 13 cierres externos.

## Entrega 293: zonas completas y métricas acotadas

Nuevo directorio de zonas con filtros del servidor, totales de toda la selección,
paginación, vínculos directos explícitos y resúmenes sin identidades ni finanzas.
La lista histórica pasa de 1+2N lecturas a un máximo de dos, conservando sus
coincidencias por ID/código/nombre y mayúsculas Python. Se mantienen altas,
tarifas, cambios, eliminaciones y comprobantes. Nuevas regresiones PostgreSQL y
navegador sintético/real, sin retirar las anteriores. Ver ENTREGA_293.md y
AVANCE_293.md. Preparación 22/35 (63%): siguen los 13 cierres externos.

## Entrega 292: filtros de flota sin ambigüedades

Inventario y directorio rechazan nombres desconocidos y parámetros repetidos con
un error privado. Las pantallas explican el fallo sin exponer el detalle recibido,
conservan filtros y requieren reintento explícito. Contratos, roles, dependencias,
modelos y recorridos anteriores conservados. Ver ENTREGA_292.md y AVANCE_292.md.
Preparación 22/35 (63%): continúan los 13 criterios externos.

## Entrega 291: consultas cancelables en flota

Cancelación explícita y espera total acotada en inventario y directorio, con
reintento manual y protección frente a respuestas/finalizaciones tardías. Modal
central y avisos inferiores derechos. Backend, contratos y dependencias conservados;
regresiones nuevas y recorridos anteriores obligatorios. Ver ENTREGA_291.md y
AVANCE_291.md. Preparación 22/35 (63%): permanecen los 13 criterios externos.

## Entregas 281 a 290: directorio paginado de repartidores

Lecturas acotadas y totales completos por snapshot, estados antiguos NULL visibles,
filtros canónicos y resúmenes sin identidades/contactos/saldos/GPS. No certifica
conexión viva, órdenes activas o elegibilidad. El catálogo anterior se conserva.
Sin migraciones/dependencias nuevas. Ver DIRECTORIO_REPARTIDORES_290.md y AVANCE_290.md.
Preparación 22/35 (63%): continúan los 13 criterios externos.

## Entregas 271 a 280: inventario completo y resúmenes privados

Vista explícita de toda la selección con totales y filas coherentes por sentencia,
cursor ligado a filtros y resúmenes JSON/CSV sin identidades. Conserva la gestión
habitual y aclara su límite de500filas. Sin migraciones nuevas; pruebas de507vehículos,
lectura única, disponibilidad y regresiones completas. Ver INVENTARIO_COMPLETO_280.md
y AVANCE_280.md. Preparación22/35(63%),13criterios externos pendientes.

## Entregas251 a260: copias de claves de vehículo entre sesiones

Copia manual mínima por cuenta en IndexedDB, transacciones sin sobrescritura,
reinicio real de navegador, lectura/aplicación/consulta separadas y retirada
solo con el comprobante original completo. Revisión offline privada sin certificar
autenticidad ni estado. API/dependencias/migraciones y recorridos anteriores
conservados. Ver COPIAS_VEHICULOS_260.md y AVANCE_260.md. Preparación22/35(63%):
continúan13criterios externos. No es respaldo automático ni coordinación de negocio.

## Entregas 241 a 250: registros verificables de vehículos

Protocolo optativo con creación/auditoría/comprobante atómicos por actor y clave,
consulta privada y original inmutable, archivos de recuperación y reintento expreso.
Conserva clientes/rutas anteriores y protege comprobantes en restauración. Requiere
upgrade aditivo antes de habilitar. Ver REGISTRO_VEHICULOS_250.md y AVANCE_250.md.
Preparación productiva: 22/35 (63%):13 criterios externos pendientes.

## Entregas 231 a 240: revisión conjunta en la aplicación

Archivos privados desde su creación, matriz visual de rondas con incidencias y
procedencia, resúmenes completos sin notas/identidades y comparación de cortes
operativos con sus intervalos explícitos. Lecturas/descargas ligadas a sesión,
modales centrales y navegador sintético/real. Ver REVISION_LOCAL_240.md,
ENTREGA_231.md a ENTREGA_240.md y AVANCE_240.md. Avance22/35(63%),13pendientes.

## Entregas 222 a 230: evidencia local, recuperación y panel

Lectura segura de evidencias, revisión y comparación de capacidad/restauraciones,
calendarios completos, invalidación inmediata y resumen JSON sin identidades.
Pruebas nuevas sin retirar las anteriores; 38 escenarios reales previstos.
Ver ENTREGA_222.md a ENTREGA_230.md y AVANCE_230.md. Preparación productiva 22/35
(63%): se conservan los 13 criterios externos, sin certificación automática.

## Entrega 221: coherencia del panel durante cambios concurrentes

Una sola sentencia PostgreSQL reúne totales, series y vistas previas canónicas.
Conserva permisos, cohortes, límites y transacciones del llamador. Incluye 14
regresiones reales y evidencia JUnit; suites y escenarios anteriores conservados.
Ver ENTREGA_221.md y AVANCE_221.md. Preparación productiva: 22/35 (63%);
continúan los 13 criterios externos pendientes.

## Entregas215 a220: preparación, recuperación y panel operativo

Instalación de navegador acotada; objetivos locales de capacidad sobre informes
de50repartidores; fases monotónicas y objetivo opcional de recuperación; panel
adaptable con respuestas coherentes; CSV diario ligado al propietario y período;
verificación sintética y con API real, más Axios1.23.0 para corregir el aviso de seguridad detectado. Ver ENTREGA_215.md a ENTREGA_220.md,
PRUEBAS_215_220.md y AVANCE_220.md. Publicación214 cerrada independientemente.

Se conservan los13 criterios productivos externos:22/35(63%). Los objetivos
120s/2000ms son del laboratorio; no constituyen SLO ni aceptación del negocio.

## Entrega 214: revisión conjunta y resultados por criterio

Tres resúmenes de cinco casos, filtros sin omisiones en exportación y matriz
offline de 1 a 20 informes. Duplicados rechazados; fallos y bloqueos conservados
frente a conformes. Casos sin ejecutar en otro informe mantienen cobertura parcial.
36 escenarios y 584 comprobaciones previstos; ver ENTREGA_214.md y PRUEBAS_214.md.
Avance productivo22/35 (63%); aceptación humana pendiente.

## Entrega 213: continuidad de la aceptación local

Revisión local de archivos v1, coincidencia de cinco datos de identidad, aplicación
expresa y conservación de resultados. Lecturas acotadas, sesiones y respuestas
tardías protegidas. Ver ENTREGA_213.md y PRUEBAS_213.md. Avance 22/35 (63%).

## Entrega 212: aceptación local y pendientes trazables

Centro para Gerente/Superadmin con 15 recorridos de operación, frontend y finanzas,
contexto bloqueado, informes parciales y fallos con observación. Catálogo único
de los 13 pendientes, responsables y evidencia; revisión offline privada que no
certifica aceptación ni eleva el porcentaje. Sesiones protegidas y modales centrales.
26 comprobaciones nuevas; 35 escenarios funcionales conservando los anteriores.
Publicación de main211 verificada: 17 trabajos, digests, cachés e inventarios.
Ver ENTREGA_212.md, PRUEBAS_212.md y ACEPTACION_LOCAL.md. Avance: 22/35 (63%).

## Entrega 211: claves locales entre pestañas y retirada revisada

Copia explícita en IndexedDB, separada por cuenta y sin sobrescrituras; lectura,
aplicación y GET separados. Retirada por comprobante completo o archivo preparado
y revisión expresa, sin cancelar una orden, sustituir recordatorios ni reenviar.
Protege sesiones y acciones tardías; modales centrales y diseño móvil conservados.
Amplía a 34 escenarios funcionales y 532 comprobaciones de navegador preservando
los anteriores. Publicación de main210 verificada: 17 trabajos, manifiestos,
digests, cachés e inventarios AMD64/ARM64. Ver ENTREGA_211.md y PRUEBAS_211.md.
Avance productivo: 22/35 (63%); 13 criterios externos pendientes.

## Entrega 210: claves de creaciones inciertas entre sesiones

Archivo mínimo de clave desde un recordatorio v2 exacto y carga local para la
cuenta original, con selección, aplicación y consulta explícita separadas.
Sin HTTP implícito, nuevos recordatorios, reenvíos ni datos del pedido. Sesiones
y respuestas tardías protegidas, errores centrales y diseño móvil conservado.
26 casos nuevos, ocho archivos y ensayo real tras cerrar el contexto original.
Ver ENTREGA_210.md y PRUEBAS_210.md. Avance 22/35 (63%); 13 criterios externos.

## Entrega 209: copias operativas de creación de órdenes

Descarga explícita desde confirmación y consulta, identidad y sesión vigentes,
comprobante completo e importes originales exactos. Sin HTTP adicional, reenvío,
cambios del recordatorio, firma digital o confirmación de pago. Errores centrales
y ajuste móvil ante avisos inferiores. 24 casos nuevos / 20 archivos y un ensayo real
con ambas vistas; 32 escenarios funcionales conservando los 31 anteriores.
Ver ENTREGA_209.md y PRUEBAS_209.md. Avance 22/35 (63%); 13 criterios externos pendientes.

## Entrega 208: comprobantes originales de creación de órdenes

Clave conservada visible y consulta manual por cuenta, sin reenvíos ni cambios
del recordatorio. Importes USD originales diferenciados del precio vigente y
del cobro; navegación por rol, sesiones y diálogos móviles protegidos.
Nuevo escenario con API real y 31 recorridos funcionales conservando los anteriores.
Ver ENTREGA_208.md y PRUEBAS_208.md. Continúan los 13 criterios de aceptación,
infraestructura y proveedores: 22/35 (63%).

## Entrega 207: copias operativas y evidencia con API real

Descarga explícita del comprobante completo validado, con identidad y sesión
vigentes, en ambas vistas. Formato diferente de la solicitud pendiente; sin
firma digital, credenciales, importación o HTTP adicional. Nuevo ensayo real de
replay de un comprobante ya confirmado, descargas móviles y tablas protegidas
sin cambios; CI amplía de 29 a 30 escenarios conservando los anteriores.
Ver ENTREGA_207.md y PRUEBAS_207.md. La aceptación, infraestructura y proveedores
siguen pendientes: 22/35 criterios (63%).

## Entrega 206: reenvío explícito con identidad original

Consulta, revisión y confirmación separadas para recuperar una eliminación
incierta usando la misma cuenta, zona, revisión y clave. Aprovecha el protocolo
idempotente existente; diario verificado, sin sobrescrituras ni reenvíos automáticos.
La confirmación puede ejecutar la eliminación por primera vez si aún no ocurrió.
Ver ENTREGA_206.md y PRUEBAS_206.md. Continúan respaldo automático, coordinación
entre clientes y los 13 criterios productivos. Avance 22/35 (63%).

## Entrega 205: copia local transaccional y retirada verificada

Copia explícita por cuenta en IndexedDB, recuperación tras cerrar la pestaña sin
replay y retirada exacta tras comprobante completo. Reserva local transaccional
entre pestañas, sin coordinar escrituras de negocio. Protección de sesión y
contratos/móvil con IndexedDB nativo. Ver ENTREGA_205.md y PRUEBAS_205.md.
Continúan respaldo automático, coordinación de negocio, recuperación de PATCH y
los 13 criterios productivos. Avance 22/35 (63%).

## Entrega204: archivo manual de recuperación

Descarga mínima de solicitud incierta e importación por su cuenta original tras
cerrar la pestaña. Consulta posterior explícita; sin replay, sobrescrituras ni
consultas automáticas. Contratos y descargas móviles verificables. Ver
ENTREGA_204.md. Continúan pendientes coordinación entre pestañas/dispositivos y
respaldo automático. Avance 22/35 (63%);13 criterios productivos sin cerrar.

## Entrega203: recuperación en la misma pestaña

Reserva verificada antes del POST y recuperación explícita tras recargar,
conservando cuenta/zona/revisión/clave; sin escrituras automáticas. Pruebas y
límites en ENTREGA_203.md. Aún pendiente coordinación entre pestañas/dispositivos
y persistencia tras cerrar la pestaña. Avance 22/35 (63%); no reemplaza aceptación
humana, infraestructura definitiva ni acuerdos SLO/RPO/RTO.

## Entrega202: interfaz de comprobantes y prueba de recuperación poblada

Adopta el protocolo de eliminación con clave visible y lectura explícita del comprobante; añade consulta independiente por cuenta y conserva el bloqueo ante404. Amplía pruebas móviles y recupera un comprobante real desde la copia sin repetir escrituras. No declara un diario persistente ni barreras entre recargas/pestañas. Ver ENTREGA_202.md y AVANCE_202.md. Integración condicionada a CI completo y publicación201 verificada. Avance 22/35 (63%),13 criterios pendientes.

## Entrega 201: comprobantes persistentes de eliminación de zonas

API transaccional con clave por actor, repetición explícita segura, consulta privada de solo lectura, permisos finales y comprobantes inmutables. SDK tipado optativo y protección de la tabla en copias/snapshots. La interfaz aún no adopta el protocolo ni recupera solicitudes entre recargas. Conserva rutas anteriores y pruebas completas. Ver ENTREGA_201.md y AVANCE_201.md. La integración exige cerrar publicación200 y CI201. Global22/35 (63%),13 criterios pendientes.

## Entrega 200: permisos después de esperas y recuperación verificable

Revalida al actor después de escrituras SQL de metadatos condicionales y revierte si sus permisos cambiaron durante la espera. Corrige el ensayo de resets móviles sin cambiar cuotas ni reintentar solicitudes; añade diagnósticos privados y preflight nativo de zonas. La integración exige cerrar CI/publicación199, cuya primera comprobación detectó un fallo conservado con sus artefactos. Ver ENTREGA_200.md y AVANCE_200.md. Continúan22/35 criterios cerrados(63%) y13pendientes.

## Entrega 199: protocolo condicional de metadatos

Implementa revisión de contenido y bloqueo de fila en PATCH/DELETE /zones/{id}/metadata, revalida permisos tras la espera y exige consulta explícita tras conflictos tipados. Conserva revisiones financieras independientes. Clientes antiguos conservan sus rutas; no se presenta como idempotencia entre sesiones ni contador de eventos. Ver ENTREGA_199.md y AVANCE_199.md. Continúan 22/35 criterios cerrados y 13 pendientes de aceptación e infraestructura.

## Entrega 198 — metadatos y eliminación verificables de zonas

La integración requiere cerrar primero CI y publicación197, main `32bb664`,
CI50667451239. La ficha y el catálogo reservan escrituras y validan acuses por
identidad; las respuestas ambiguas mantienen la barrera al cerrar/reabrir y tras
GET, incluso con404. La recarga de un DELETE confirmado es explícita y su fallo
no lo reenvía. Se retiran borradores ante401/403 y se descartan respuestas tardías.
Errores centrales privados; código de hasta20 caracteres sin recortes y diseño
colorido conservado.84 contratos nuevos y20 escenarios móviles con22 capturas;
casos anteriores y comandos de CI conservados. Backend/API/dependencias, finanzas
y OTP intactos. Siguen CAS de metadatos e idempotencia persistente, aceptación,
infraestructura, proveedores y SLO/RPO/RTO. Global22/35 (63%), rendimiento2/4.
Ver ENTREGA_198.md, ZONAS_OPERACIONES_VERIFICABLES.md y AVANCE_198.md.

## Entrega 197 — alta de zonas, catálogo y permisos de consulta

Publicación 196 cerrada: main `91e0d0d`, CI50632685139 con 17 trabajos correctos,
SHA de artefactos, digests de constructores, inventarios AMD64/ARM64 y cachés
verificados. El alta de zonas incorpora envío único, acuse completo, aislamiento
por sesión y barrera ante resultados inciertos. La actualización del catálogo
es explícita y conserva la última lista válida ante respuestas incorrectas.
Operador mantiene las consultas de catálogo, ficha, tarifas y factores sin
controles de escritura. 74 contratos nuevos y 14 escenarios móviles sintéticos,
con 16 capturas; se conservan los quince casos anteriores de flota y CI previo.
Backend/API/dependencias, finanzas y OTP intactos. Siguen recuperación de edición
y eliminación de metadatos, concurrencia condicional e idempotencia persistente,
además de aceptación, infraestructura, proveedores y SLO/RPO/RTO. Global 22/35,
rendimiento 2/4. Ver ENTREGA_197.md y ZONAS_ALTA_VERIFICABLE.md.

## Entrega 196 — altas de vehículos y revisión manual de resultados

CI y publicación 194 reconfirmados; publicación 195 cerrada con 17 trabajos,
SHA de artefactos, digests de constructores, inventarios AMD64/ARM64 del lock y
cachés verificados. El alta conserva su diseño colorido e incorpora reserva
inmediata de envío, acuse completo, aislamiento por sesión/rol y errores privados
en modal central. Los resultados inciertos bloquean reenvíos y orientan al
catálogo para revisión manual, sin atribuir registros encontrados ni automatizar
consultas. La navegación de éxito es explícita. 54 contratos nuevos y diez
escenarios móviles sintéticos, con doce capturas; los quince casos previos de
flota y todos los comandos de CI se conservan. Backend/API/dependencias,
finanzas y OTP intactos. No añade idempotencia persistente. Continúan aceptación,
infraestructura, proveedores y SLO/RPO/RTO; global 22/35, rendimiento 2/4.
Ver ENTREGA_196.md y VEHICULOS_REGISTRO_VERIFICABLE.md.

## Entrega 195 — recuperación de ediciones de vehículos y calendario de Caracas

La integración exige cerrar primero la publicación 194. La ficha conserva su
estructura colorida y CAS; añade aislamiento por sesión/rol/vehículo, envío único,
acuse validado, errores centrales privados y consulta explícita tras resultados
inciertos sin repetir PATCH. La lectura reemplaza el borrador y no atribuye
cambios observados al envío anterior. El vencimiento se clasifica en Caracas.
48 contratos nuevos y ocho escenarios móviles sintéticos con doce capturas;
los ensayos anteriores se conservan. Backend, dependencias, finanzas y OTP intactos.
Continúan aceptación, infraestructura, proveedores y SLO/RPO/RTO; global 22/35 y
rendimiento 2/4. Ver ENTREGA_195.md y VEHICULOS_EDICION_RECUPERACION.md.

## Entrega 194 — descargas de dependencias de CI acotadas y verificables

Preparación explícita de PostGIS y Redis, reintentos solo de descargas transitorias,
plazos limitados y comprobación de digests. Los contenedores usan imágenes ya
preparadas; el arranque y las pruebas no se repiten ni se omiten. Informes separados
por perfil y errores privados. 25 contratos nuevos; 486 herramientas en total.
La publicación 193 se verifica antes de integrar. Backend, frontend, finanzas,
OTP y dependencias operativas intactos. Continúan infraestructura, aceptación y
SLO/RPO/RTO; global 22/35 y rendimiento 2/4. Ver ENTREGA_194.md y DEPENDENCIAS_CI.md.

## Entrega 193 — bajas de flota y recuperación por lectura

La integración requiere verificar primero la publicación 192. El catálogo de
vehículos conserva filtros, estructura y revisiones. El diálogo bloquea envíos
simultáneos, valida el acuse y permite consultar por GET un resultado incierto
sin repetir PATCH ni atribuir una modificación observada. Conserva el bloqueo
al reabrir y ante recargas fallidas. El modal mantiene sus acciones visibles en
móvil y descarta respuestas tardías tras cambios de sesión o desmontaje.
30 pruebas nuevas y escenarios Chromium 320/390; las aserciones anteriores se
conservan. Backend, finanzas, OTP, API y dependencias operativas intactos.
Continúan aceptación, infraestructura y SLO/RPO/RTO; global 22/35 y rendimiento
2/4. Ver ENTREGA_193.md y VEHICULOS_BAJA_RECUPERACION.md.

## Entrega 192 — integridad de paquetes y revisión de una instantánea

Publicación 191 cerrada primero: main b1400a6, CI50403228212 con 17 jobs,
digests, inventarios publicados AMD64/ARM64 y exportaciones de caché verificados.
El comando nuevo comprueba los cinco archivos de la captura y prepara revisiones
usando los mismos bytes validados. Conserva los controles de publicación,
historial y configuración; rechaza corrupción, mezcla y tipos ambiguos.
32 contratos nuevos y dos ejemplos CI; backend/frontend operativos intactos.
Se aísla del plazo de producción un ensayo Redis de atomicidad cuyo fallo se
reprodujo con ACK tardío; cuota y aserciones se conservan y producción sigue en 250 ms.
No autentica archivos editados ni despliega o revierte datos.
Siguen infraestructura, registro vivo, compatibilidad, SLO/RPO/RTO y aceptación;
global 22/35 y rendimiento 2/4. Ver ENTREGA_192.md y PAQUETES_PUBLICACION.md.

## Entrega 191 — captura de evidencias y revisión offline

Publicación 190 cerrada primero: main `84e96d9`, CI50318151151, sus 17 jobs,
digests, inventarios publicados AMD64/ARM64 y exportaciones de caché verificados.
El nuevo colector de solo lectura reúne páginas y ZIP, coteja su SHA256, detecta
cambios de run y produce entradas para la revisión 190 sin modificarla.
38 contratos nuevos y dos ejemplos CI validan límites, privacidad, archivos,
historial y planes. Backend/frontend, dependencias y controles previos intactos.
No firma archivos ni despliega o revierte datos. Siguen infraestructura,
autenticidad conservada, compatibilidad, SLO/RPO/RTO y aceptación;
global 22/35 y rendimiento 2/4. Ver ENTREGA_191.md y CAPTURA_PUBLICACION.md.

## Entrega 190 — cotejo de publicación e historial para reversión

La publicación 189 quedó verificada antes de aplicar esta entrega. Los nuevos
módulos cotejan run, jobs completos y últimos intentos, artefacto, SHA256 e
historial Git local. Rechazan evidencia parcial, mezclada o alterada, sin
confundir consistencia con autenticidad externa. Conservan la revisión189 y
no despliegan ni revierten datos. 36 contratos nuevos y dos ejemplos CI
verifican planes, historial y privacidad. Backend/frontend y comandos previos
permanecen intactos. Siguen infraestructura, compatibilidad, SLO, RPO/RTO y
aceptación; global 22/35 y rendimiento 2/4. Ver ENTREGA_190.md y
EVIDENCIAS_PUBLICACION.md.

## Entrega 189 — revisión offline de reversión de imágenes

Publicación 188 cerrada primero: main `dfd2a41`, CI50216789415 con 17 jobs,
digests, inventarios publicados AMD64/ARM64 y exportaciones GHA verificados.
Un comando prepara una revisión con imágenes por digest y conserva toda la
configuración actual; no despliega, contacta clústeres ni revierte datos.
27 contratos nuevos y dos ejemplos validados contra Kubernetes 1.34 cubren drift,
privacidad, entradas y preservación. Backend/frontend y pruebas anteriores intactos.
Siguen infraestructura, compatibilidad, ensayo real de reversión, SLO y aceptación;
global 22/35 y rendimiento 2/4. Ver ENTREGA_189.md y REVERSIÓN_OFFLINE.md.

## Entrega 188 — diagnóstico local de disponibilidad y capacidad

Publicación 187 verificada primero: main `90d3b48`, CI50203069346 con 17 jobs,
digests publicados, inventarios AMD64/ARM64 y exportaciones GHA aprobados.
Un comando de solo lectura reúne liveness, readiness y las métricas de contraseñas
y Redis, sin confundir capacidad ocupada, retirada, fallo de cierre o dependencia
caída. Treinta y un contratos nuevos y 16 informes nativos/48 GET en ambas imágenes
verifican transporte acotado, privacidad y disponibilidad/caída/recuperación.
Backend y frontend permanecen intactos. Siguen umbrales/SLO, monitoreo externo,
infraestructura y aceptación; rendimiento 2/4 y global 22/35.
Ver ENTREGA_188.md y DIAGNOSTICO_OPERATIVO_LOCAL.md.

## Entrega 187 — observación del ciclo de vida Redis sin consumir cuota

Publicación186 verificada primero: mainc36d8df/CI50187716336 con17jobs, digests,
inventarios AMD64/ARM64 y exportaciones GHA aprobados. Once gauges adicionales
sin etiquetas exponen propietarios capturados, reservas y retiro; sync añade
reclamación/cierre/fallo. No consultan Redis ni cambian cuotas, clientes o relojes.
27 contratos backend incluyen tres débitos reales;14contratos del lector acotado
y16lecturas de imágenes verifican disponibilidad/caída/recuperación conservando
las series7locales/9contraseñas y los ensayos anteriores. Se requieren591controles
tempranos/4718backend/297herramientas antes de integrar el commit exacto.
No observa otros procesos Celery ni instala alertas. Continúan SLO/hardware,
infraestructura, alertas y aceptación; rendimiento2/4/global22/35.
Ver ENTREGA_187.md y REDIS_LIMITES_HTTP.md.

## Entrega 186 — propiedad del trabajador hasta el cierre real

Publicación185 cerrada primero: main0844913/CI50053617755 con17jobs aprobados,
digests, inventarios AMD64/ARM64 y exportaciones GHA. Reproduce y corrige que el
contexto síncrono liberara propietario y bloqueo antes de drenar/cerrar Redis.
Conserva su semántica sin espera adicional: el último hilo notifica una sola vez
tras el cierre exitoso; fallos mantienen la barrera retirada. HTTP sigue separado.
21 contratos nuevos incluyen tres casos Redis reales;14 contratos del auxiliar y
seis casos nativos en dos imágenes verifican cuotas, ACK y cierre, sin SQL ni
limpieza ajena. Conserva los ensayos185 y todos los recorridos anteriores.
Se requieren564 controles tempranos/4691backend/283herramientas antes de integrar
el commit exacto. Continúan SLO/hardware, infraestructura, alertas y aceptación;
rendimiento2/4/global22/35. Ver ENTREGA_186.md y REDIS_LIMITES_HTTP.md.

## Entrega 185 — propietario Redis retirado y apagado verificable

Publicación 184 cerrada primero por CI49972546095/17jobs, digests, inventarios
AMD64/ARM64 y ambas exportaciones GHA. La sesión asíncrona retira admisiones,
conserva su cliente mientras drena y espera la limpieza incluso ante cancelación
repetida. Impide crédito local durante el cierre y rechaza ACK posteriores a la
retirada sin devolver consumos. Fallos de limpieza conservan una barrera retirada.
18 contratos nuevos incluyen tres casos de débito real Redis; ocho contratos
verifican que los cuatro procesos de imágenes terminen con marcadores completos,
sin SIGKILL/OOM/reinicio. Conserva todos los ensayos anteriores. Se exigen 543
controles tempranos y 4.670 backend antes de integrar el commit exacto.
Continúan SLO/hardware, infraestructura, alertas y aceptación; rendimiento 2/4,
global 22/35. Ver ENTREGA_185.md y REDIS_LIMITES_HTTP.md.

## Entrega 184 — dos API con Redis compartido y avisos privados

Verificación de publicación 183 iniciada primero; preparación 184 en rama aislada
mientras termina, sin integrar hasta cerrar CI/digests/inventarios/cachés 183.
Dos procesos de cada imagen backend comprueban cuota compartida, caída y recuperación
sin reiniciar API: seis informes/66 solicitudes inválidas entre ambos perfiles,
sin credenciales ni tablas de usuarios. Capturas Docker prueban procesos distintos
y restricciones. El aviso de cuota omite identidad, IP y ruta arbitraria manteniendo
su política/respuesta. Un auxiliar solo de pruebas conserva evidencia acotada
si vuelve el fallo Redis intermitente, cuya causa no se declara resuelta.
15 contratos backend y 27 de herramientas nuevos; se requieren 525 controles
tempranos y 4.652 backend antes de integrar. Conserva todos los ensayos anteriores.
Continúan SLO, hardware, infraestructura, monitoreo/alertas y aceptación:
rendimiento 2/4/global 22/35. Ver ENTREGA_184.md y REDIS_LIMITES_HTTP.md.

## Entrega 183 — observación del pool de contraseñas y HTTP de producción

Nueve series Prometheus sin etiquetas distinguen ocupación, rechazos, trabajo
completado, excepciones y reservas retiradas antes de ejecutar. Conservan el
snapshot anterior, admisión, cancelación, 503 y límites; no contienen datos de
cuentas ni confirman éxito HTTP/SQL. La observación no consume capacidad y lleva
no-store. Dos comandos aditivos verifican las imágenes con/sin SDK y con/sin Redis:
cuatro lecturas reales sin escrituras. Se requieren 21 casos backend y 14 contratos
nuevos del lector, junto a todos los controles previos. Corrige la espera
del auxiliar anidado de workers y exige su finalización, sin reducir casos ni plazos. Publicación 182 cerrada
por CI 49928839501, digests, inventarios y cachés antes de editar. Siguen infraestructura,
alertas/umbrales acordados, carga representativa y aceptación. Ver ENTREGA_183.md
y MONITOREO_CONTRASENAS.md; no certifica capacidad productiva (2/4; global 22/35).

## Entrega 182 — mezcla de GPS y lecturas propias de cincuenta cuentas

Nuevo ensayo de 9 rondas/120 s:450 heartbeats y 900 lecturas de perfiles/órdenes propias,
con 200 documentos físicos aprobados, identidad/propietario y fecha GPS verificados.
Limpieza conservadora de 350 filas y 200 archivos propios, marcadores exclusivos y
comparación de 28 tablas/volumen completo. Conserva todos los controles anteriores.
Los 26 contratos de herramientas y tres de worker PostgreSQL/PostGIS se verifican
con el CI del commit exacto antes de integrar. Publicación 181 cerrada por CI 49702900277,
digests, inventarios y cachés. R3 requiere todavía SLO/hardware/aceptación; no se
declara capacidad productiva. Rendimiento 2/4/global 22/35. Ver ENTREGA_182.md.

## Entrega 181 — GPS sin envíos simultáneos y desconexión verificable

Corrige seis regresiones reproducidas y añade 61 controles de presencia, sesión y
pantalla. Retira callbacks antiguos, usa cadencia monotónica, espera el GPS pendiente
antes de offline y conserva incertidumbre ante un ACK perdido o contradictorio.
Mensajes en modal central/avisos inferiores derechos y controles móviles verificables.
Conserva finanzas, backend y todos los ensayos previos; añade Chromium sobre el
frontend compilado con API/GPS sintéticos. Publicación 180 cerrada por CI 49683456830,
digests, inventarios y cachés. Continúan aceptación en dispositivos, carga mixta,
SLO, hardware e infraestructura. Rendimiento 2/4 y global 22/35 sin inflarlos.
Ver ENTREGA_181.md y PRESENCIA_REPARTIDOR.md.

## Entrega 180 — preparación eficiente y lecturas prolongadas de 50 cuentas

Reutiliza solo el hash real de la contraseña fija de preparación entre pruebas;
conserva cuentas aisladas, operaciones criptográficas reales y todos los casos.
Añade un ensayo de 13 rondas y 1.300 lecturas durante al menos 120 segundos, con
50 identidades, propietarios verificados, cadencia sin recuperación de retrasos y
limpieza de sus filas exclusivas. Controla p95 local por endpoint y ronda y protege
28 tablas originales. Los 23 contratos nuevos elevan herramientas a 194;
conserva 4.613 backend y 510 controles tempranos requeridos antes de integrar.
La publicación 179 está cerrada por CI 49644282281, digests, inventarios y cachés.
Las lecturas prolongadas preparan R3: faltan mezcla de negocio, SLO, hardware,
infraestructura y aceptación. Rendimiento 2/4; global 22/35.
Ver ENTREGA_180.md, PREPARACION_PRUEBAS.md y RENDIMIENTO_LOCAL.md.

## Entrega 179 — tres operaciones del CRUD de credenciales protegidas

Dos hashes asíncronos pasan por el pool acotado; la creación reclama correo
canónico, la búsqueda compatible lo reconoce y la actualización bloquea la cuenta vigente. Desactivar invalida
credenciales una sola vez y no rehabilita JWT antiguos tras reactivar. Los tres
métodos conservan cambios pendientes del llamante al rechazarlos antes de SQL.
38 contratos locales y nueve PostgreSQL; CI temprano510/completo4613 requeridos.
No se cambian rutas públicas. Ver ENTREGA_179.md y CREDENCIALES_CRUD.md.
Continúan carga mixta/SLO, infraestructura y aceptación; rendimiento2/4/global22/35.
La publicación178 se verificó con CI49599064929 e inventarios por digest.

## Entrega 178 — sesión síncrona optativa con Lua y cuota compartida

Adaptador propietario para trabajadores, tres estrategias compartidas con async,
admisión acotada, sin reintentos/fallback y cierre que drena reservas. Contexto
local HTTP conservado incluso ante inicio de sesión dentro de su callback.
46 contratos nuevos/12 Redis nativos, 275 pruebas locales de cuotas aprobadas.
Restan migración/retiro explícitos del legado, carga sostenida, SLO e infraestructura.
Rendimiento 2/4; global22/35. Ver ENTREGA_178.md y REDIS_LIMITES_HTTP.md.

La marca HTTP identifica su hilo para que un contexto copiado no omita Redis en
un trabajador; regresión reproducida y corregida antes de integrar.

Aislamiento de loop limitado a las pruebas nuevas, con regresión de orden entre
módulos y restauración del loop previo; adaptador de aplicación conservado.

## Entrega 177 — débito Redis atómico con reposición exacta

Ruta asíncrona token_bucket con TIME de Redis, débito entero exacto, plazo y
admisión compartidos. 43 contratos nuevos/28 nativos; comparación contra modelo
Python, frontera grande y cancelación tras commit. Redis síncrono sigue pendiente.
Modo local predeterminado y rutas HTTP deslizantes conservados. Sin despliegue.
Rendimiento 2/4; global 22/35. Ver ENTREGA_177.md y REDIS_LIMITES_HTTP.md.

<!-- Entrega176: ventana fija Redis asíncrona con admisión compartida. -->

## Avance de la entrega 176

La ruta asíncrona admite también ventanas fijas, con lectura, decisión, conteo y
caducidad en una operación Lua. Conserva las claves y el script deslizante de 175,
y ambas estrategias comparten 64 operaciones pendientes y el plazo de 250 ms.
Rechazos no renuevan la caducidad ni aumentan el contador; el retroceso del reloj
o estado dañado rechaza sin reiniciar crédito. Añade 33 contratos, 19 con Redis
real, conservando los anteriores: 374 tempranos y 4.477 backend requeridos.
El middleware continúa usando ventana deslizante y el modo local por defecto.
Los adaptadores síncronos y token_bucket siguen pendientes; no cierra carga
sostenida, hardware ni aceptación. Ver ENTREGA_176.md y REDIS_LIMITES_HTTP.md.

<!-- Entrega175: presupuesto HTTP Redis asíncrono y atómico opcional. -->

## Avance de la entrega 175

El middleware ofrece una ventana deslizante compartida mediante asyncio y una
operación Lua atómica. Conserva el modo local por defecto; el opt-in crea/cierra
su cliente dentro de la aplicación. La caída o resultado incierto de Redis
rechaza sin reintento ni cuota local alternativa. Admisión acotada a 64 operaciones
y plazo de 250 ms; claves opacas con caducidad y eventos simultáneos distintos.
Añade 46 contratos, siete con Redis real, preservando los anteriores (341 tempranos,
4.444 backend). La publicación 174 está verificada completamente.
Rendimiento permanece 2/4 y global22/35; siguen carga sostenida, SLO, hardware y
aceptación. Los adaptadores síncronos de otras estrategias no se declaran migrados.
Ver ENTREGA_175.md y REDIS_LIMITES_HTTP.md. Sin despliegue ni activación automática.

<!-- Entrega174: 50 sesiones distintas y criterio de capacidad auditable. -->

## Avance de la entrega 174

Añade un ensayo de 50 identidades HTTP distintas de repartidor con pedidos propios
no vacíos, rechazo de pedidos ajenos, medición por endpoint y limpieza de sus datos.
Requiere cero errores, p95 técnico de laboratorio de hasta2.000ms, eliminación de
las150filas de prueba y conservación de28 tablas originales. Mantiene los ensayos
anteriores. El cierre del segundo control de rendimiento depende del CI aprobado;
OBJETIVOS_CAPACIDAD.md define los cuatro controles y conserva carga sostenida e
infraestructura final pendientes. No mide logins ni certifica producción.
Ver ENTREGA_174.md y RENDIMIENTO_LOCAL.md.

<!-- Entrega173: admisión acotada de trabajo de contraseñas. -->

## Avance de la entrega 173

Los ocho sitios asíncronos ya trasladados al pool comparten ahora una cota de
reservas bcrypt por proceso, incluyendo las que esperan un hilo. La saturación
rechaza inmediatamente con HTTP503 y Retry-After2, sin ejecutar el cálculo.
La cancelación de una petición no libera el cupo de un hilo todavía activo;
una reserva retirada antes de comenzar nunca puede ejecutar trabajo después.
PASSWORD_WORK_CAPACITY permite1..32 reservas (4 por defecto). No certifica
capacidad del hardware ni cuota entre procesos. Continúan Redisasync/atomicidad,
revisión de adaptadores CRUD antiguos, carga/SLO, aceptación e infraestructura.
Ver ENTREGA_173.md.

<!-- Entrega172: token_bucket local contabilizado y métricas agregadas. -->

## Avance de la entrega 172

El fallback token_bucket consume y repone crédito real, incluso al fallar Redis,
con deuda entera, almacenamiento acotado y un temporizador por presupuesto.
La expiración no borra consumos posteriores. Añade siete series Prometheus
agregadas por proceso, sin etiquetas de identidad ni consumo de cuota al leer.
40 casos nuevos conservan los de la 171 y elevan el control temprano a 254.
Redis sano, rutas y políticas del middleware permanecen. No hay continuidad
de cuota entre backends ni certificación de capacidad. Continúan Redisasync/
atomicidad, admisiónbcrypt, aceptación e infraestructura. Ver ENTREGA_172.md.

<!-- Entrega171: presupuestos locales de tasa con almacenamiento acotado. -->

## Avance de la entrega 171

El fallback de ventanas fija y deslizante limita presupuestos, eventos y longitud
de identidad, libera historiales vencidos y rechaza saturación sin expulsar
presupuestos activos. Conserva los contratos de autenticación, HTTP y CORS;
protege la admisión local entre hilos y evita recargas por retroceso del reloj.
Añade 49 casos; el control temprano conserva los anteriores y suma 214. No
certifica capacidad ni aplica un límite distribuido entre procesos. Redis,
token_bucket y admisión de bcrypt siguen requiriendo revisión. Ver ENTREGA_171.md.

<!-- Entrega170: administración sin bloquear y autorización después de esperas. -->

## Avance de la entrega 170

Las tres rutas administrativas de alta de usuario, alta de repartidor y cambio
de contraseña usan bcrypt en el pool y revalidan actor, versión y rol después de
esperar. Revisan el rol del objetivo bajo bloqueo y repiten la comprobación tras
esperar un vehículo, sin añadir bloqueo de actor ni invertir el orden de flota.
Añaden 43 casos (15 HTTP/SQLite y 28 PostgreSQL) y elevan el control temprano a
147, conservando los casos anteriores. Los contratos anteriores de correo y flota
usan un actor persistido; sus cuerpos de prueba permanecen. Continúan capacidad,
aceptación e infraestructura externas. Ver ENTREGA_170.md.

<!-- Entrega169: verificación de contraseña con contexto vigente. -->

## Avance de la entrega 169

El login público y el compatible verifican bcrypt en un hilo y vuelven a comprobar
la identidad y sus credenciales antes de continuar. Ambos conservan la versión
verificada antes de esperar la política, impidiendo adoptar una revocación nueva
por un refresco del objeto ORM. Dieciocho contratos SQLite y veinte PostgreSQL
prueban progreso, rechazo sin escrituras, cambios concurrentes y tokens antiguos
inutilizables. Rechaza la sesión con cambios pendientes sin borrarlos. El control
temprano conserva 66 casos y añade 38. Los tres cálculos
de 168 y sus garantías se conservan. Administración, admisión/capacidad y cierres
externos siguen pendientes. Ver ENTREGA_169.md.

<!-- Entrega168: cálculo de contraseñas sin bloquear el bucle. -->

## Avance de la entrega 168

El registro público y el adaptador de cuentas trasladan tres cálculos bcrypt al
pool de hilos existente, conservando transacciones y sesiones SQL en su bucle.
Trece contratos comprueban progreso de otra petición, compatibilidad, fallos y
cancelación sin efectos parciales. Tres casos PostgreSQL conservan reservas de
correo, bloqueos de fila e incrementos de revocación. El control temprano añade
16 casos a los 50 anteriores. Los hashes administrativos y de login requieren
revisión adicional de políticas en vivo y permanecen fuera de este bloque.
Sin cambios visuales, migraciones o dependencias. Ver ENTREGA_168.md.

<!-- Entrega167: concurrencia de credenciales y comprobantes de creación. -->

## Avance de la entrega 167

La renovación en curso se comprueba frente a cierre de sesión, recuperación de
contraseña y cambio administrativo: los dos tokens emitidos con la versión
anterior quedan inutilizables. Las carreras de revocación y creación coordinan
el inicio y esperan todas sus tareas con un plazo común. La revocación durante
una creación comprueba el rechazo después de la pausa y el rollback conjunto de
orden y comprobante. Se conservan las aserciones anteriores y los contratos de
la aplicación. El control temprano amplía sus 45 casos a 50; los comprobantes
conservan su control independiente. Ver ENTREGA_167.md.

<!-- Entrega166: coordinación de recuperación de contraseña. -->

## Avance de la entrega 166

Los siete casos de recuperación de contraseña coordinan carreras, cambios de
cuenta y expiración con plazos comunes y cierre de tareas, conservando las
aserciones de seguridad y PostgreSQL real. Los hashes de preparación no bloquean
el bucle. Seis contratos genéricos amplían el coordinador sin alterar la interfaz
de RequestPause; el CI verifica 45 casos antes de la suite completa. Sin cambios
del servicio de contraseña ni de la aplicación. Ver ENTREGA_166.md.

<!-- Entrega165: coordinación nativa de pruebas concurrentes de políticas. -->

## Avance de la entrega 165

Cancelación, cierre y asignación prueban revocaciones durante la operación mediante
HTTP ASGI nativo y sesiones PostgreSQL independientes. Un mecanismo compartido
controla la pausa, los errores y la cancelación sin dejar tareas pendientes al
cerrar la prueba. Conserva los 22 casos y añade diez contratos del mecanismo;
el CI los verifica antes de la suite completa. El ensayo OTP sincroniza su
comprobación de envío único con la petición retenida. Sin cambios de aplicación,
interfaz, datos, permisos o paquetes. Ver ENTREGA_165.md.

<!-- Entrega164: autorización de escrituras GPS y disponibilidad. -->

## Avance de la entrega 164

Cinco escrituras GPS/online comparten la política de propietario o gerencia.
Los demás roles se rechazan antes de consultar al repartidor y las identidades
ajenas no pueden modificarlo. Los contratos prueban JWT real y filas persistidas,
rechazo sin efectos y conservación de las operaciones autorizadas. Rutas,
OpenAPI, lecturas y operación de pedidos conservan sus contratos. Ver ENTREGA_164.md.

<!-- Entrega163: integridad de las entradas GPS y conservación de precisión. -->

## Avance de la entrega 163

Las entradas GPS comparten límites y rechazan mediciones no finitas. Tracking
conserva la precisión opcional y protege las llamadas internas antes de SQL.
Los heartbeats exponen UTC explícito; el cliente valida metadatos y conserva
las coordenadas validadas frente a claves incluidas en la telemetría. Se mantienen
permisos, reglas de actividad, unidades y contratos históricos mediante un delta
revisable de tres modelos. Ver ENTREGA_163.md.

<!-- Entrega162: serialización UTC explícita en seguimiento GPS. -->

## Avance de la entrega 162

La ingesta, Redis/WebSocket, posición actual, historial e hidratación GPS publican
instantes con zona UTC explícita. Conservan microsegundos, ausencias, coordenadas
y permisos. La interfaz mantiene compatibilidad con fechas anteriores sin zona.
Sin cambios visuales, migraciones o dependencias. Ver ENTREGA_162.md.

<!-- Entrega161: validación de rangos en consultas financieras compatibles. -->

## Avance de la entrega 161

Transacciones, ganancias propias, reporte de órdenes y conciliación compatibles
rechazan períodos invertidos con HTTP400 antes de consultar datos financieros.
Comparan instantes UTC y preservan permisos, límites abiertos, importes y moneda
histórica ausente. Se mantienen el resumen y los contratos exactos anteriores.
Sin cambios visuales o migraciones. Ver ENTREGA_161.md.

## Avance de la entrega 160

La publicación de imágenes reutiliza etapas de dependencias mediante cachés
separadas de BuildKit para backend y frontend. Conserva imágenes base actuales,
reconstruye la etapa final del backend y mantiene gates, plataformas, digests,
pruebas e inventarios. El beneficio queda por medir con caché poblada; no es
capacidad comercial certificada. Ver ENTREGA_160.md.

## Avance de la entrega 159

Las consultas financieras compatibles convierten las fechas con zona a UTC en
lugar de eliminar el desplazamiento. Conservan fechas civiles y sin zona según
sus contratos anteriores y rechazan desbordamientos con HTTP400. Pruebas de
transacciones y ganancias del propietario con filas persistidas comprueban
instantes equivalentes sin escrituras. No migra importes de compatibilidad ni
altera libros, BCV o pagos. Ver ENTREGA_159.md.

## Avance de la entrega 158

Los filtros de auditoría rechazan con HTTP400 las fechas cuyo desplazamiento
horario desborda el rango UTC. Conservan los límites válidos y rechazan antes
de ejecutar SQL o generar CSV. Ver ENTREGA_158.md. La aceptación operativa,
capacidad representativa e infraestructura continúan pendientes.

## Avance de la entrega 157

La auditoría administrativa obtiene total y filas de un corte SQL y estabiliza
los empates; el resumen separa correctos, advertencias y fallos. Corrige instantes
con zona y búsqueda literal, y rechaza CSV parciales si el conjunto excede el
límite. La interfaz conserva filtros y conflictos en modal, ofrece confirmación
inferior derecha y mantiene márgenes en móvil. Añade aceptación de navegador
contra API real y protección del historial de auditoría. Ver ENTREGA_157.md.

Las entregas154–156 fijaron runtime e inventarios y añadieron ensayos exploratorios
de lecturas y sesiones por rol. No sustituyen capacidad representativa, aceptación
operativa/administrativa, proveedores reales o infraestructura. El plan semanal
mantiene esos cierres condicionados a evidencia.

## Avance de la entrega 148

El catálogo del Operador consulta páginas, búsqueda y estado en el servidor,
con total verificado y consulta confirmada separada de los borradores. Retira
la necesidad de descargar el catálogo compatible acotado, conserva precios exactos
y muestra referencias de asignación para revisión. Añade recuperación acotada
de offsets, aislamiento de sesión y presentación adaptable. El resumen de Nueva
Orden conserva posición fija solo en escritorio y refuerza su captura móvil.
Sin cambios de permisos, backend, esquema o dependencias. Ver ENTREGA_148.md.

## Avance de la entrega 147

El ensayo local incorpora un perfil de páginas actuales de órdenes y entregas,
validación de metadatos e identidades y protección de 26 tablas, incluidos los
comprobantes de creación. Permite objetivos p95 explícitos por endpoint y etapa,
con fallos registrados sin exponer datos. CI conserva el perfil anterior y ejecuta
también el nuevo antes de restaurar el respaldo. Son muestras pequeñas de un
laboratorio: siguen pendientes volumen, hardware y objetivos representativos.
Sin cambios de aplicación, esquema o dependencias. Ver ENTREGA_147.md.

## Avance de la entrega 146

El formulario utiliza los comprobantes del servidor de145. Conserva una clave
mínima antes del POST, recupera por GET sin reenviar y presenta importes originales
separados del detalle actual. Un 404, conflicto o error conserva el bloqueo; los
recordatorios1 siguen en revisión manual. La clave persiste hasta una acción
explícita incluso después del éxito. Nuevos contratos y recorridos verifican la
pérdida real de la respuesta, recuperación y respaldo con comprobante poblado.
La presentación móvil mantiene botones completos y modales centrados.
Ver ENTREGA_146.md. Continúan los pendientes externos y la aceptación siguientes.

# Cierre para producción — orden acordado

Actualizado con la entrega 169. Las notas de entregas anteriores son históricas;
los avances posteriores resuelven algunos de los pendientes que describían.
Este registro distingue implementación local,
pruebas y operación externa. No asigna porcentajes sin criterios de aceptación.

## 1. Ciclo operativo completo

La entrega 89 comprueba por HTTP y Chromium reales: alta del repartidor,
documentos y revisión, permisos, asignación, recogida, ruta, entrega, fallos con
y sin bono, cancelación, saldos, reserva/rechazo y aprobación contable de retiros.
La UI real del repartidor completa una orden; las repeticiones no duplican bonos
ni reservas. También permite reportar comercio cerrado sin salir de la recogida.
Quedan la aceptación del usuario y repetir el recorrido en staging.
Una aprobación contable EN_PROCESO no acredita una transferencia bancaria.

## 2. Moneda y pagos — bloque en curso

Decisión confirmada por el usuario: **Venezuela, base contable USD y conversión a
VES con la tasa oficial BCV del día**.

La entrega 90 incorpora un registro diario de referencias BCV verificadas
manualmente y cotizaciones independientes USD/VES: precisión decimal, redondeo
HALF_UP, fecha del servidor en Caracas, revisión concurrente, reintentos sin
duplicados y comprobantes que conservan su tasa. Las referencias y cotizaciones
persistidas rechazan UPDATE, DELETE y TRUNCATE. Una corrección crea otra revisión.
La API y la pantalla indican que el origen es manual y que no confirman pagos.

La entrega 91 identifica nuevas órdenes, movimientos y retiros en USD, separa
saldos/reservas de registros sin moneda y conserva el historial anterior en null.
Impide aprobar un retiro antiguo contra USD, reetiquetar unidades o sobrescribir
una caché sin moneda verificable. Los reportes USD excluyen datos sin denominación;
la UI conserva su historial y deja de inferir ganancias desde órdenes sin asiento.

La entrega 92 guarda precios nuevos de órdenes con NUMERIC y artículos decimales,
protege ediciones por revisión y conserva los Float anteriores. Los reportes añaden
un subconjunto exacto, sin convertir los indicadores históricos.

La entrega 93 vincula el precio exacto y su revisión a un comprobante USD/VES con
referencia BCV conservada. Incluye revisión visual, reintentos sin duplicados,
permisos, recuperación por enlace e historial inmutable. Una cotización de orden
no acredita cobro ni modifica saldos; los cambios posteriores no recalculan el
documento anterior.

La entrega 94 incorpora cobros de clientes en efectivo USD/VES, transferencia y
pago móvil VES, con abonos parciales y revisión manual por otro gerente o
superadministrador. Los pendientes reservan capacidad sin acreditar cobro; solo
la decisión independiente reconoce USD verificados. Conserva cotización y BCV,
referencia única por caja/cuenta, auditoría e historial inmutable, con reintentos
sin duplicados. El precio se protege mientras existan cobros pendientes o
verificados. Una cancelación expone una devolución pendiente y conserva el cobro.

La entrega 95 añade devoluciones parciales o totales de cobros verificados en
órdenes canceladas o fallidas. Conserva la moneda y BCV del cobro original, con
asignación acumulada de centavos y una sola solicitud en curso por cobro.
Distingue solicitud, aprobación independiente, ejecución declarada y verificación
independiente de la salida. Una ejecución observada mantiene su reserva hasta
comprobar el pago o confirmar expresamente que no salió dinero. El historial es
inmutable y el saldo neto de devolución procede de un libro separado.

La entrega 96 añade el libro exacto de cobros y devoluciones verificados: USD
contable y monedas originales USD/VES separadas, totales por día/medio/caja,
fechas de Caracas y CSV completo del mismo snapshot. No suma libros de riders,
no reconoce pendientes y no representa utilidad ni confirmación bancaria.
La entrega 97 migra las pantallas Resumen y Reportes a una consulta decimal:
precios exactos de órdenes, movimientos procesados del libro canónico y
solicitudes de retiro se presentan separados, con exclusiones trazables y CSV
completo del mismo snapshot. Se retiran de estas vistas los indicadores que
mezclaban devengos con retiros para estimar margen. No se deduce utilidad ni
confirmación bancaria. Las rutas numéricas anteriores permanecen como
compatibilidad; falta migrar a sus demás consumidores y revisar moneda histórica.

La entrega 98 migra las lecturas de Inicio, Productividad y Mis Ganancias del
repartidor a importes exactos. Corrige las ganancias inferidas desde el precio
de órdenes y separa los créditos registrados del saldo disponible. El saldo
exacto conserva el cálculo canónico de reservas, verifica el libro USD y no
habilita retiros con cifras por confirmar. El formulario de solicitud conserva
su contrato e idempotencia anteriores; sigue pendiente migrar sus límites de
compatibilidad y los demás consumidores numéricos.

La entrega 99 completa el formulario de retiro con importes exactos e
idempotencia conservada. La entrega 100 resuelve la carga del catálogo de órdenes
cuando una asignación necesita revisión, conservando las referencias originales.
La entrega 101 migra el resumen y catálogo de auditoría de repartidores a cadenas
USD exactas, con corte de una sola sentencia, exclusiones trazables y consulta
directa por perfil. No resta solicitudes pendientes para inventar disponibilidad.
La entrega 102 migra el listado y detalle de transacciones del gerente a registros
decimales: conserva signo, moneda original, saldos ausentes y filas con importes
por revisar. Añade lectura coherente, CSV trazable y una presentación adaptable.
La entrega 103 migra el historial y la administración de retiros a páginas
decimales exactas y un detalle con historial completo del mismo corte SQL. Conserva
cursores HMAC y contratos de mutación, con confirmación de decisiones comprobada
en centavos y recuperación explícita. Añade CSV de página y separa saldos históricos,
subtotal de solicitudes y disponibilidad.
La entrega 104 migra las tablas del detalle de auditoría: precios NUMERIC
versionados, bonos conservados y movimientos exactos, con CSV de las páginas y
metadatos independientes. No convierte precios Float históricos ni deduce la
moneda del bono desde la orden. La entrega 105 registra USD en los nuevos snapshots de bono, junto con importe,
tipo y fecha, y protege su identidad y campos contra cambios, borrado y truncado
en PostgreSQL. Los snapshots anteriores mantienen la moneda NULL, incluidos los
bonos cero y cierres sin snapshot. Los fallos no bonificables no crean moneda ni
un crédito cero. La auditoría v2 muestra la unidad conservada; la v1 permanece
compatible.
La entrega 106 migra la configuración y simulación de bonos a texto decimal,
con revisión s2 sobre el JSON almacenado, auditoría del valor original y guardado
concurrente protegido. El escenario usa exclusivamente snapshots USD del mismo
corte SQL y hace explícitos los registros excluidos. Productividad y el detalle
de órdenes del repartidor consultan bonos y componentes conservados por una
lectura exacta del propietario, sin COP, estimaciones desde configuración actual
ni aritmética Float del desglose. Cero y ausencia siguen separados. Los contratos
numéricos anteriores permanecen como compatibilidad; continúa la revisión de los
demás consumidores monetarios y de los requisitos externos.

La entrega 107 migra los precios de los listados de operador y repartidor y los
detalles de orden/entrega a la lectura versionada de la orden. Conserva centavos,
artículos y revisión, separa cero y ausencia, y comprueba el vínculo entrega/orden.
Los errores de precio no ocultan el detalle operativo ni reconstruyen importes.
El total se presenta como precio registrado, sin afirmar deuda pendiente, cobro
verificado o ganancia. No añade endpoints ni migra datos. Quedan los multiplicadores de zonas y los consumidores aún no revisados.
La entrega 108 sustituye los saldos del perfil por libro USD, reservas y disponible
canónicos, con acceso financiero para Gerente/Superadmin, aislamiento de sesión
y reintento independiente. El Operador conserva únicamente el perfil operativo.
No modifica históricos ni confirma pagos bancarios.
El plugin tailwindcss-animate se clasifica como herramienta de construcción,
con versiones intactas y controles de seguridad conservados. El aviso abierto
GHSA-fc5q-39xc-vjpf de picomatch sigue pendiente para esas herramientas; la
clasificación no equivale a un parche del proveedor.

Faltan la revisión explícita de moneda histórica, el cierre de los demás reportes
monetarios sobre decimales, la conciliación bancaria automática de cobros y devoluciones y la
aplicación de tasas BCV conservadas a liquidaciones VES
y la obtención automática fiable del BCV. La cotización independiente o ligada a la orden sigue siendo
`quotation_only`; no acredita conversión de saldos anteriores o pago bancario.
La consulta HTTPS al BCV respondió 503 durante el bloque de referencias; no se
sustituyó por tasas de prueba ni se omitió TLS. Véase
[MONEDA_VENEZUELA.md](MONEDA_VENEZUELA.md).

Bancos indicados por el usuario: Banco de Venezuela, Banesco, Provincial,
Mercantil y BOD. Falta verificar los canales oficiales y la entidad operativa
actual de BOD, obtener acceso técnico y homologar cada integración. No se
asocian automáticamente los alias históricos de cajas/cuentas a un banco.
La integración exige
confirmación externa verificable, prevención de duplicados y conciliación; no
se declara un pago ejecutado a partir de un cambio de estado local.

## 3. Integraciones y facturación

Completar y homologar los proveedores necesarios para el lanzamiento: pagos,
notificaciones, mapas y conectores comerciales elegidos. Confirmar el alcance
fiscal para Venezuela; los adaptadores DIAN/SAT existentes no acreditan emisión
oficial ni cobertura del país seleccionado.

## 4. Procesamiento fiable

La entrega 119 guarda el comprobante visible de asignación y los canales externos
permitidos junto con la orden, entrega y auditoría, desde los puntos de entrada
manual, automático y de servicios. Conserva reintentos sin duplicados y utiliza
el consumidor persistido; detiene envíos cuya asignación ya no corresponde al
destinatario. La entrega 120 añade la señal WebSocket después del commit
exterior, con aislamiento de sesión y recuperación REST ante fallo de Redis.
La entrega 121 reconcilia periódicamente la bandeja incluso con un WebSocket
sano, para recuperar señales perdidas sin exigir abrir la campana.
La entrega 122 agrega el comprobante interno de entrega completada en los tres
puntos de cierre, dentro de su transacción operativa y financiera, con deduplicación
y señal privada posterior al commit. Conserva OTP y no acredita pagos externos.
La entrega 123 incorpora avisos internos de fallo y cancelación, con rollback,
deduplicación, propiedad y señal posterior al commit. El fallo en gerencia exige
motivo y cierra orden/entrega mediante la operación coordinada; bloquea el cambio
genérico incompleto y conserva las observaciones. No reconstruye avisos históricos.
La entrega 124 añade la cola externa de los tres cierres para el mismo repartidor,
con plantilla/canal/preferencias vigentes, marcador confirmado antes del proveedor
y retención sin reenvío automático cuando el resultado es incierto. Gerente y
Superadmin pueden registrar una aceptación verificada o una revisión que conserva
la incertidumbre, con auditoría e idempotencia. No convierte aceptación en lectura
ni pago. Quedan extender el protocolo a los eventos anteriores, la consulta
externa automática, idempotencia y homologación de cada proveedor.
Ver ENTREGA_123.md y ENTREGA_124.md.
Ver ENTREGA_119.md, ENTREGA_120.md y NOTIFICACIONES_DURABLES.md.

La entrega116 agrega comprobantes de solicitud/aprobación/rechazo a la bandeja visible y deja los canales externos autorizados en la cola existente, junto con la transacción financiera. Comprueba cancelación y consumidores simultáneos, protege pendientes frente a retención y añade programación Celery explícita. No garantiza exactamente una entrega externa ni convierte aceptación del proveedor en entrega/pago; quedan los otros eventos y la conciliación de resultados ambiguos. Ver NOTIFICACIONES_DURABLES.md.

La entrega 115 persiste el aviso interno de solicitud de retiro junto con solicitud e historial. Comprueba rollback y reintentos concurrentes sin avisos duplicados. Cierra la ventana de pérdida de ese aviso específico; no equivale a una cola durable para todos los eventos ni a entrega bancaria o externa exactamente una vez.

Completar persistencia de eventos pendientes, recuperación de tareas tras caídas,
reintentos y conciliación sin efectos duplicados. Verificar la coordinación de
workers y programación, con observabilidad operativa.

## 5. Staging e infraestructura

Preparar dominio, TLS, secretos, PostgreSQL/Redis y almacenamiento persistente;
validar migraciones y compatibilidad de versiones con datos representativos.

## 6. Recuperación y rendimiento

La entrega 129 añade una referencia local acotada de lecturas secuenciales y
concurrentes, con percentiles, errores, throughput y comparación de snapshots
operativos/monetarios. CI conserva el informe y exige lecturas correctas y datos
protegidos iguales. No representa carga productiva ni objetivos SLO acordados;
continúa pendiente el ensayo representativo de capacidad. Ver RENDIMIENTO_LOCAL.md.

Restaurar realmente un respaldo de base y documentos, comprobar recuperación
ante fallos y ejecutar pruebas de carga con objetivos de capacidad acordados.
Verificar alertas y procedimiento de reversión del despliegue.

## 7. Aceptación y pantallas

La entrega 130 corrige la bandeja personal de notificaciones: aislamiento de
sesión, datos conservados ante fallos, acuses comprobados para lectura/eliminación
y recuperación GET sin repetir escrituras. Renueva la presentación adaptable,
con modales centrales y avisos inferiores derechos. Chromium comprueba controles
en escritorio/móvil y el laboratorio real verifica acciones sobre filas sintéticas,
exclusión de avisos ajenos y conservación de las tablas protegidas e historial
original. Sigue pendiente la aceptación de todos los recorridos. Ver ENTREGA_130.md.

La entrega 118 corrige el cierre con OTP desde el catálogo del gerente: diálogo de confirmación, código en JSON, errores corregibles y consulta de recuperación. Añade envío explícito al correo del destinatario por Gerente/Superadmin, con generación segura si falta el código, preservación de códigos previos, auditoría y espera entre reintentos. Requiere SMTP configurado y correo válido; falta validar recepción real con el proveedor elegido. Conserva la validación central y la compatibilidad de la API. Se prioriza la incidencia reportada antes de continuar los avisos de asignación.

La entrega 117 corrige la superposición de la barra secundaria del repartidor sobre el encabezado de la campana. La aceptación comprueba puntos de impacto del encabezado, recibo y enlace en cuatro anchos con el layout real y en el ciclo funcional; no basta la visibilidad del DOM. Conserva el aspecto y los contratos financieros.

La entrega 115 verifica el rol de API antes de montar pantallas, da salida explícita a perfiles sin portal y añade aceptación restaurada de identidad/acceso para seis roles. No completa sus recorridos de negocio ni los portales de Cliente/Auditor.

Pruebas manuales del negocio en escritorio/móvil y corrección de incidencias.
Completar los recorridos propios de CLIENTE/AUDITOR si forman parte del alcance
del lanzamiento; disponer del rol en API no equivale a tener su portal completo.

## 8. Publicación controlada

CI del commit candidato aprobado, protección efectiva de main y environments,
credenciales mínimas, imágenes identificadas por digest y plan de despliegue
revisado. La aplicación del despliegue productivo sigue siendo una acción
separada autorizada explícitamente; no se realiza desde este registro.

La entrega 99 migra el formulario de solicitud a saldo exacto y montos USD en
texto decimal, conservando claves v1 y recuperación incluso sin saldo disponible.
El ciclo real comprueba reserva de 10.01 y recuperación tras perder la respuesta
sin duplicados. Continúan pendientes otros consumidores numéricos y las respuestas
de compatibilidad del servidor; no se considera conciliación ni liquidación bancaria.

La entrega 100 corrige el bloqueo del listado de órdenes por un vínculo de
repartidor contradictorio: lectura de revisión, referencias conservadas y cambios
bloqueados solo en las filas afectadas. No repara automáticamente el historial.
Los catálogos auxiliares ya no ocultan órdenes confirmadas. Se prioriza esta
incidencia reportada; la migración monetaria de auditoría operativa sigue pendiente.

La entrega 109 incorpora tarifas USD explícitas por zona con almacenamiento
decimal, revisión, bloqueo de fila y auditoría atómica. La migración aditiva
conserva los Float originales sin conversión o backfill. La creación ya no
presupone 4000; la configuración ausente no se presenta como USD cero.
La interfaz separa tarifas y edición operativa, permite leer al Operador y
reservar el guardado a Gerente/Superadmin. No conecta automáticamente estas
tarifas al cálculo de precios ni cambia bonos. Esa regla deberá definirse
expresamente antes de activar un cálculo por zona o distancia.

La entrega 110 incorpora factor decimal explícito por zona, revisión y auditoría
atómica. Los cinco cierres aplican la fórmula completa cuando el factor está
confirmado; las zonas sin confirmar conservan sus reglas anteriores. Se captura
el factor completo y su procedencia sin alterar los snapshots previos de dos
decimales. La migración es aditiva y protege las capturas nuevas de modificaciones
y backfill. Queda revisar los parámetros base JSON de los escritores y mantener
separadas las liquidaciones del pago bancario y de la configuración actual.

La entrega 111 completa la lectura textual decimal de los bonos base JSON en los cinco cierres. Coordina las filas existentes con guardados de configuración mediante bloqueos compartidos, mantiene fallbacks por vía y evita la caché ORM para el insumo. No reescribe settings/historia ni amplía el alias de desglose de base a una captura completa. Continúa la revisión de lectores monetarios de compatibilidad y requisitos externos.

La entrega 112 incorpora respaldo offline y restauración mantenidos del laboratorio, con arranque HTTP de la API en copia y comprobación de documentos, permisos e historial. CI añade el ensayo con la imagen candidata. No cierra recuperación productiva: faltan objetivos RPO/RTO, staging, carga y procedimientos/alertas operativas. Ver RECUPERACION_LOCAL.md.

La entrega 113 añade aceptación de navegador sobre la restauración con API/web candidatas: login real, órdenes/zonas, sesión y escritorio/móvil. Verifica que el historial se conserva después de navegar y bloquea destinos/mutaciones ajenos al ensayo. No acredita todos los roles/recorridos ni despliegue real en staging, RPO/RTO o capacidad productiva.

La entrega 114 corrige el recorte de «Nueva Orden» y la compresión de filtros en pantallas estrechas. Conserva los contratos operativos y añade comprobaciones de geometría y obstrucción por control en cinco anchos, tanto en la imagen web con datos sintéticos como sobre la restauración real. Reproduce además el recorte por un ancestro sin overflow global, para evitar el falso positivo de la comprobación anterior. Integra en su rama de revisión los cambios de 113 que se habían fusionado únicamente en la rama de 112 después de integrar esta en main. Siguen pendientes los demás recorridos/roles, staging, RPO/RTO, capacidad y las integraciones externas indicadas arriba.

La entrega 115 incluye además la migración aditiva de notificationtype: incorpora las etiquetas que el modelo ya declaraba, sin reescribir filas. El downgrade conserva esas etiquetas para evitar pérdida de datos. Aplicar el upgrade antes de habilitar las nuevas escrituras; revisar también las plantillas antiguas que presentan amount_cents como dólares. No se migró la base original ni producción.

La entrega 125 extiende el marcador persistente y la revisión de resultados
inciertos a asignaciones y retiros. Revalida el último evento de asignación y
el estado, dueño, importe y moneda del retiro. Los avisos históricos sin
protocolo se bloquean para revisión técnica sin presumir que no se enviaron;
la retención conserva esos bloqueos. El panel de notificaciones permite revisar
los siete eventos sin reenviar ni acreditar pagos. Continúan pendientes los
proveedores reales, su consulta de resultados, el procedimiento para resolver
bloqueos técnicos y la aceptación externa. Ver ENTREGA_125.md.

La entrega 126 incorpora cierre administrativo de bloqueos técnicos con revisión
vigente, referencia, auditoría, idempotencia e historial separado. Conserva la
evidencia original y detiene la ejecución sin reenviar ni confirmar pagos. Los
intentos inciertos válidos siguen retenidos para revisión del proveedor. El acta
se conserva mientras exista el aviso. Quedan proveedores reales y consulta de
resultados, y un procedimiento independiente si se necesitara emitir un nuevo
aviso antiguo con seguridad verificable; no existe reenvío forzado. También
continúan aceptación, infraestructura y recuperación productiva.

La entrega 127 incorpora diagnóstico privado y de solo lectura de SMTP, SMS y
PUSH. Comprueba presencia/formato, flags, cifrado, componentes y metadatos locales
sin exponer valores ni contactar proveedores. Incluye guía de configuración segura.
No habilita credenciales o canales, ni acredita conexión o recepción. Continúan
pendientes configuración real autorizada, homologación con destinos, consulta de
resultados y los demás requisitos externos de operación productiva.

La entrega 128 prepara una variante explícita de imagen con SDK Twilio/FCM,
resolución conjunta y comprobación de dependencias. CI exige seguridad y pruebas
de contenedor de ambas variantes, incluido un contrato offline de los SDK reales
sin red ni credenciales. No selecciona la variante en el despliegue ni habilita
canales. Continúan pendientes homologación externa, resultados y requisitos de
aceptación, capacidad e infraestructura. Ver ENTREGA_128.md.

La entrega 131 fortalece preferencias personales: acceso por perfil verificado,
cambios parciales externos y recuperación mediante consulta tras un acuse perdido,
sin repetir PUT ni alterar preferencias internas o ajenas. Incluye revisión de
concurrencia visible, borradores protegidos y navegador sintético/real en CI.
No habilita proveedores ni acredita recepción. El endpoint conserva su semántica
actual sin CAS por celda. Continúan los requisitos externos y operativos arriba.
Ver ENTREGA_131.md.

La entrega 132 fortalece el perfil propio del repartidor: identidad y revisiones
verificadas, cambios parciales, confirmación de vehículo propio, empresa de solo
lectura y recuperación por consulta sin repetir guardados. CI incluye navegador
con API real y fixtures retirados, comprobando los efectos documentales y la
conservación de 24 tablas originales. No modifica reglas del backend ni cierra
homologación externa, aceptación, capacidad o infraestructura. Ver ENTREGA_132.md.

La entrega 133 sustituye los interruptores locales sin consumidores de la
configuración del operador por el editor de notificaciones real de cuenta y accesos
operativos. Conserva claves antiguas sin reinterpretarlas, aislamiento de sesión,
escritura parcial y recuperación GET sin reenvío. Añade aceptación con API real como
Operador y 21 tablas protegidas conservadas. No habilita proveedores ni modifica
mapa o aceptación de turnos. Continúan requisitos externos y operativos. Ver
ENTREGA_133.md.


La entrega 134 unifica los mapas de gerente y operador con Leaflet y las lecturas
operativas existentes. Retira simulación de GPS y el fondo de demostración,
conserva coordenadas/fechas recibidas, permisos, cronología y recuperación; añade
vista móvil y pruebas con API real en ambos roles sin alterar ubicaciones originales.
Los destinos proceden del catálogo validado de órdenes, consultado en páginas
de 50 con límite y rechazo de truncamiento; no son el total de órdenes activas.
Las teselas del ensayo son sintéticas: siguen pendientes requisitos y aceptación
del proveedor cartográfico, conectividad/dispositivos reales y demás condiciones
productivas. Ver ENTREGA_134.md.


La entrega 135 completa la programación de turnos y fortalece catálogo y detalle:
fechas de Caracas explícitas, paginación real, aislamiento de sesión, errores
centrales, verificación de respuestas y recuperación GET sin repetir escrituras.
La creación actual carece de idempotencia de servidor: el recordatorio por cuenta
y pestaña bloquea reenvíos locales inciertos, sin prometer exactamente una creación
entre sesiones/dispositivos. No ofrece cancelar turnos activos ni interpreta la
asistencia administrativa como ubicación, presencia física o pago. CI añade el
recorrido real con turnos/asistencia desechables y comparación de 24 tablas
originales. Continúan aceptación, capacidad, idempotencia distribuida si se exige
y requisitos externos. Ver ENTREGA_135.md.

La entrega 136 añade idempotencia persistente a la creación HTTP de turnos con
clave explícita por actor. El frontend nuevo usa su clave conservada; PostgreSQL
serializa solicitudes y confirma turno/comprobante juntos. Repeticiones válidas
devuelven el mismo turno actual y cambios de contenido responden 409. Conserva
la creación independiente de clientes antiguos sin encabezado y la recuperación
GET sin reenvío automático. Requiere migración aditiva previa; el downgrade
destructivo está bloqueado para conservar los comprobantes. No deduplica claves
diferentes ni reconstruye solicitudes históricas sin clave. La eliminación del
repartidor con comprobantes responde 409 y conserva el historial; el bloqueo
de fila coordina el borrado con nuevas creaciones. CI verifica concurrencia,
rollback y navegador real con 25 tablas originales conservadas. Continúan los
demás requisitos externos y operativos. Ver ENTREGA_136.md.

La entrega 137 incorpora consulta privada del comprobante por cuenta y clave:
recupera la identidad exacta y el estado consultado del turno sin inferirlo de
horarios ni repetir el POST. Conserva revisión explícita, recordatorios antiguos,
404 sin permiso de reenvío, aislamiento de sesión y errores centrales. La tarjeta
del resultado se adapta a móvil y conserva el último dato verificado con aviso
ante fallos transitorios; una denegación oculta la información privada. Las
pruebas reales cambian solo el horario/notas del fixture y comprueban la misma
identidad después del cierre, con las 25 tablas originales protegidas intactas.
No añade migraciones ni amplía acceso a comprobantes de otras cuentas. Continúan
los requisitos externos y operativos arriba. Ver ENTREGA_137.md.

La entrega 138 habilita al Operador en la lectura paginada, con los mismos datos
que su lector anterior, sin nuevos permisos de escritura. Unifica los catálogos de entrega de gerente y operador, retira
la ventana fija de 100 registros y sus filtros temporales locales, y fortalece
el detalle del operador con identidad comprobada, fechas de Caracas, coordenadas
validadas y recuperación de lectura sin escrituras. El precio exacto conserva
su consulta independiente. Los errores se muestran en modal central; un 401/403
retira datos privados en catálogo y detalle. CI amplía la aceptación sintética
y real de ambos roles, controles móviles y 25 tablas protegidas sin mutaciones
ni fixtures. Sin migración nueva. Continúan aceptación de negocio, infraestructura,
capacidad e integraciones externas. Ver ENTREGA_138.md.

La entrega 139 fortalece detalle y catálogo de órdenes del operador: lectura
privada validada, recuperación explícita, errores centrales, datos retirados
ante401/403 y fechas de Caracas. Retira navegación a un perfil inexistente y
vincula la entrega verificada; conserva precios exactos y distingue los estados
actuales y las fechas registradas. Amplía aceptación de navegador sintético y
real con controles móviles y25tablas protegidas sin escrituras. Reutiliza API y
permisos actuales; sin migración nueva. Continúan los requisitos externos y
operativos arriba. Ver ENTREGA_139.md.

La entrega 140 migra el detalle de órdenes de gerencia al precio versionado y
lectura privada compartida. Desacopla repartidores, conserva módulos financieros
y reemplaza asignaciones optimistas por confirmación verificada y recuperación
GET con recordatorio por cuenta/orden/pestaña, sin reenvío automático. Refuerza
permisos, storage, estados, coordenadas y presentación móvil. Conserva backend
y reglas; el marcador local no añade idempotencia distribuida ni CAS. Amplía
pruebas de navegador sintéticas de ACK y lecturas con API real, preservando 25
tablas y los recorridos financieros previos. Sin migración nueva. Continúan los
requisitos externos y operativos arriba. Ver ENTREGA_140.md.

La entrega 141 migra tarjetas y CSV del catálogo gerencial al precio versionado USD,
con revisiones, exclusiones históricas explícitas y fechas de Caracas. Añade
paginación visual de 20/50/100 sobre la lectura cargada, alcance y exportación
de todos los resultados filtrados. Conserva el lector acotado de diez páginas
HTTP de 100 y el rechazo de consultas parciales: no añade paginación estable ni
filtros del servidor para catálogos mayores. Refuerza mensajes de lectura sin
cuerpos arbitrarios del servidor, modal central y retirada de datos ante 401/403.
Conserva revisión de asignaciones contradictorias y mutaciones, backend sin cambios
y sin migración. El esquema CSV cambia y sus consumidores deben revisarlo.
Amplía pruebas sintéticas y el recorrido real de lectura con 25 tablas protegidas;
continúan requisitos externos y operativos. Ver ENTREGA_141.md.

La entrega 142 incorpora GET /orders/page para GER/SUP/OP con total y filas de
una sola sentencia, filtros y orden determinista con nulos al final, conservando
precios y referencias. La lectura anterior también estabiliza empates y rechaza
parámetros fuera de rango; no cambia ámbitos de acceso existentes. Añade cliente
validado, pruebas PostgreSQL (incluido offset1000 sobre1027órdenes) y lecturas
reales de ambos roles sin escrituras. No fija snapshot entre páginas ni cambia
aún la pantalla/CSV141; sigue pendiente migrar la interfaz y definir exportación
completa coherente para consultas mayores. Sin migraciones ni índices nuevos.
Capacidad y demás condiciones externas/operativas permanecen. Ver ENTREGA_142.md.


## Entrega 143: catálogo conectado al servidor

La pantalla de órdenes utiliza páginas del servidor y búsqueda explícita en
todo el conjunto filtrado, con recuperación de offsets fuera de rango. Puede
navegar más allá de 1.000 órdenes. La exportación diferencia página visible y
consulta completa, esta última limitada a 1.000 resultados y obtenida mediante
una lectura SQL coherente; el exceso se rechaza sin archivo parcial. CSV con
alcance, total y filtros. No se conserva una instantánea entre peticiones.

Se mantienen pendientes capacidad con carga representativa, aceptación manual
y condiciones externas de producción. Sin migraciones, índices o despliegue
de aplicación en esta entrega. Ver ENTREGA_143.md.


## Entrega 144: revisión de creación y resultados inciertos

El formulario de creación incorpora confirmación con precios exactos, bloqueo
inmediato de doble envío y retirada de respuestas tardías tras cambiar sesión
o abandonar la pantalla. Conserva un recordatorio mínimo por cuenta y pestaña
antes de enviar; ante resultado incierto exige revisión sin reenvío automático.
El éxito confirmado muestra ID y precio, con navegación explícita. Los errores
se muestran en modal sin detalles internos. Se mantienen Gerente/Superadmin/
Operador y el formulario colorido. Sin cambios del backend ni migraciones.

El recordatorio local no es un comprobante del servidor ni idempotencia entre
pestañas o clientes. Sigue pendiente diseñar y probar un comprobante de creación
por actor/clave/huella, recuperación autorizada y concurrencia, conservando la
compatibilidad de clientes anteriores. Ver ENTREGA_144.md.
