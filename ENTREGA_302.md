# Entrega 302: carga combinada y aceptación conjunta

El usuario acordó 50 repartidores simultáneos durante 900 segundos, p95 máximo
de 1000 ms por GPS, perfil y órdenes propias, y un ciclo completo por minuto:
15 órdenes. El perfil se conserva en `business-worker-reference.json`.

La ejecución real detectó una incompatibilidad: Kombu 5.7.0 exige redis-py 6.1
o posterior, mientras el runtime fijaba 5.0.7. Se actualiza a 6.4.0 y se
regeneran ambos locks con hashes en AMD64/ARM64, conservando todas las demás
versiones. La regresión verifica que el transporte acepta el cliente instalado;
el consumidor real y los controles de cuotas/cierre siguen siendo obligatorios.

## Ensayo con trabajo real

`business_worker_capacity.py` conserva las 61 ráfagas de 50 identidades de la
referencia anterior, sus muestras iniciales, las renovaciones normales de sesión,
la documentación habilitante y el rechazo de órdenes ajenas. Añade 90 llamadas
HTTP de negocio: crear, asignar, recoger, iniciar, completar con OTP y consultar
el cierre, para cada una de las 15 órdenes. Las asigna a los mismos repartidores
de carga; sus lecturas admiten la orden semilla y la nueva orden propia.

Un consumidor Celery real, solo en el perfil Compose `capacity`, procesa dos
evaluaciones SLA por orden. La primera debe persistir una alerta y la segunda
debe conservarla sin duplicarla. Se usa una antigüedad sintética declarada para
ejercitar el vencimiento; los estados, comprobantes y bonos se escriben mediante
las API existentes. El OTP permanece en memoria y nunca se exporta.

La cola combina el marcador del laboratorio con el UUID exclusivo del ensayo.
El consumidor tiene concurrencia uno, límite de una CPU y 512 MiB, sin Beat,
correo ni proveedores externos. El registro de tareas sigue siendo el canónico.
Un módulo de instrumentación exclusivo de testing registra PID, cola y tiempos
del proceso consumidor, sin argumentos. La revisión exige 30 tareas completadas,
15 alertas, 15 repeticiones sin duplicados y al menos 15 tareas solapadas con las
ráfagas de repartidores. También exige solapamiento HTTP de negocio en las 30
ráfagas correspondientes a apertura y cierre.

Una conexión privada persistente a Python dentro de la imagen API evita que la
carga mida importaciones de nuevos intérpretes en cada ráfaga. Los controles
exigen el marcador de testing y propiedad de cada orden, entrega y asiento.
Se detiene el consumidor antes de retirar sus datos. La conservación se compara
contra todas las tablas del laboratorio y los archivos originales.

El modo requiere `--restore-laboratory` y un laboratorio exclusivo de testing.
Antes de sembrar guarda un dump privado de PostgreSQL con SHA256 y permisos 0600.
Tras medir detiene el muestreo de recursos y el consumidor, retira los documentos
propios y compara las 55 tablas, excluyendo únicamente registros cuya propiedad
del ensayo se validó. Un cambio ajeno impide restaurar. Cierra las conexiones de
la API, confirma que no quedan clientes y restaura el respaldo en una transacción;
reinicia la misma API y verifica todas las filas y los dos triggers históricos.
No desactiva las protecciones de bonos ni intenta borrar entregas congeladas.
La ventana de recursos incluye la medición completa; la recuperación posterior
se acredita por separado, sin descartar muestras fallidas del periodo medido.
Antes del ensayo prolongado, un recorrido breve completa una orden real con OTP,
ejecuta dos tareas SLA y comprueba la recuperación completa. Publica únicamente la
fase alcanzada y hashes; un fallo detiene la prueba antes de consumir los 15 minutos.

## Aceptación funcional

La pantalla `/manager/admin/acceptance` permite descargar el recorrido conjunto
de los 15 casos, con página, acción, resultado esperado y declaración actual.
Agrupa operación, interfaz y administración; omite notas privadas, cuentas y
datos del equipo. El JSON privado conserva el detalle existente. Ambos formatos
usan la misma protección de sesión y los mismos controles de ronda.

El catálogo pasa a versión 2. Los informes históricos de versión 1 conservan su
base 22/35 y siguen siendo revisables; los nuevos usan 23/35. Se rechaza mezclar
una versión con la base de otra. Importar, consolidar o declarar casos conformes
no aprueba aceptación ni aumenta por sí mismo el avance.

## Condición de integración

El cierre R3 y el catálogo 23/35 quedan condicionados a la aprobación del nuevo
ensayo y la revisión independiente de sus artefactos para el SHA exacto del PR.
No debe integrarse esta entrega si falta una orden, tarea, muestra, limpieza,
solapamiento o si algún p95 de la mezcla supera un segundo. El CI nuevo bloquea
la publicación; los controles y presupuestos anteriores permanecen activos.
Las comprobaciones del PR, SHA, resultados, imágenes y copias se conservan en el
informe de cierre. R4 y las aceptaciones humanas siguen pendientes.
