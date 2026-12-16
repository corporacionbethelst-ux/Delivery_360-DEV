# Capacidad: criterio de cierre y alcance de los ensayos

## Objetivo confirmado

El responsable confirmó para la entrega 174 **50 repartidores conectados
simultáneamente**. El ensayo local usa 50 cuentas, perfiles activos y pedidos
distintos. Esta confirmación fija la concurrencia objetivo; el hardware definitivo,
el volumen diario y los objetivos de servicio productivos siguen por definir.

## Cuatro controles del frente de rendimiento

| Control | Evidencia necesaria | Situación |
| --- | --- | --- |
| R1. Referencia local reproducible | Lecturas acotadas, métricas y datos originales conservados | Cerrado antes de 174 |
| R2. Concurrencia local de repartidores | 50 identidades HTTP distintas, pedidos propios no vacíos, denegaciones ajenas, cero fallos y objetivo técnico de laboratorio cumplido | Cerrado; repetido y verificado en179 |
| R3. Carga sostenida del negocio | Mezcla acordada de lecturas, GPS, escrituras, workers y sesiones, con duración y SLO aceptados | Pendiente |
| R4. Infraestructura definitiva | Repetir en el servidor objetivo, con datos representativos, recursos, alertas y margen de capacidad medidos | Pendiente |

R2 quedó aprobado; el frente está en **2/4 (50%)**. R3 y R4 conservan
sus pendientes; la cantidad de pruebas o líneas de código no cierra esos controles.
El PR y el informe del commit exacto son la evidencia de aprobación de R2.

## Objetivo técnico del laboratorio

El CI de 174 exige p95 de **hasta 2.000 ms por endpoint y etapa**, cero errores
HTTP/transporte/formato y conservación de datos. Es un umbral técnico del ensayo,
configurable con `--max-p95-ms`; no constituye un SLA productivo acordado.

Se miden perfiles propios y páginas de órdenes propias. Hay una pasada secuencial
con 100 lecturas y tres rondas con hasta 50 lectores, otras 300 lecturas. Cada
ronda incluye ambos endpoints para todas las cuentas. Se verifican además 50
identidades mediante `/auth/me` y 50 rechazos de pedidos ajenos. No se cuentan
los rechazos esperados 403 como errores de carga: son comprobaciones separadas.
Un 429 o una respuesta 200 con datos de otro propietario sí hacen fallar el ensayo.

Las sesiones usan JWT emitidos por la primitiva oficial durante la preparación
de los datos, dentro de la imagen API marcada del laboratorio. La API valida
cada JWT contra una cuenta persistida. No se ejecutan ni se miden 50 logins HTTP,
ni se modifican los límites por IP para evitarlos. El informe declara ese alcance.
La carga de login y recuperación de contraseñas pertenece al futuro control R3.

El informe diferencia 50 sesiones autenticadas, lectores configurados y máximo
observado de llamadas cliente en curso. No atribuye ese máximo al número de
consultas simultáneas en PostgreSQL. Tampoco mide conexiones WebSocket/GPS,
usuarios humanos, sesiones prolongadas, proveedores o rendimiento del frontend.

## Preparación, limpieza y protección de datos

El programa solo acepta el laboratorio propio marcado de `compose.testing.yml`,
publicado en loopback y con la imagen identificada. La preparación verifica además
`ENVIRONMENT=testing` y el marcador de la base dentro de la API. Inserta 50 usuarios,
50 perfiles y 50 órdenes de prueba en una transacción. Los tokens solo viajan por
stdin/stdout capturados y memoria; no se guardan en el informe ni se imprimen.

Las lecturas no hacen escrituras de negocio. Al terminar, incluso ante fallos, la
limpieza usa IDs derivados del identificador único de la ejecución y etiquetas de
propiedad de las filas de prueba. Se comprueba que no quede ninguna de esas filas.
Se comparan huellas de 28 tablas, incluidos usuarios y auditoría, antes de preparar
los datos y después de limpiar. Cualquier diferencia o limpieza incompleta falla.
No se truncan tablas, vacía Redis, desactiva autenticación ni cambian cuotas.

## Lo que todavía debe acordarse para producción

- Mezcla real de operaciones y frecuencia de GPS/consultas de cada repartidor.
- Volumen de órdenes, datos históricos y duración sostenida del ensayo.
- Latencias p95/p99 y tasa de errores admisibles para el negocio.
- CPU, RAM, discos, red, procesos, PostgreSQL/Redis y proveedores del servidor final.

El ensayo de laboratorio aporta evidencia para esa decisión; conserva explícitamente
`production_capacity_verified=false`.

## Preparación de R3 en la entrega 180

Un control adicional mide lecturas de 50 cuentas durante al menos 120 s:13 rondas,
1.300 lecturas, 50 denegaciones ajenas y cadencia sin ráfagas de recuperación. Aplica
el umbral técnico local de 2.000 ms por endpoint/ronda y protege 28 tablas originales.
Se conserva el control R2 anterior de 400 lecturas. No mide GPS, escrituras, login o
WebSocket ni una mezcla aceptada de negocio; no cierra R3. Mantiene explícitos
production_capacity_verified=false y sustained_business_load_verified=false.
Los resultados y la limpieza deben verificarse en el CI del commit que se integre.

# Ensayo mixto de la entrega 182

La prueba GPS+perfil+órdenes propias añade 1.350 operaciones en 120 s/9 rondas de 50 cuentas,
sin retirar las lecturas anteriores. Mantiene autorización y revisión documental
reales con 200 archivos sintéticos, cadencia 15 s, limpieza y protección del volumen.
El objetivo p95≤2.000 ms por endpoint/ronda sigue siendo técnico de laboratorio.
R3 continúa abierto hasta acordar SLO y carga representativa y validar el hardware;
R4 mantiene infraestructura/aceptación pendientes. Rendimiento 2/4 y global 22/35.
Ver ENTREGA_182.md; no interpretar el ensayo como capacidad productiva certificada.
