# Revisar y comparar evidencias locales

Las nuevas herramientas son offline y requieren POSIX (Linux/Docker). Leen como
máximo 2 MiB por archivo regular, rechazan enlaces, FIFO, JSON duplicado y valores
no finitos. El destino debe ser nuevo; se crea con permisos 0600. Un incumplimiento
del objetivo local conserva el resumen y devuelve error; un archivo inválido no
produce un resultado válido. Nunca se sobrescriben fuentes o informes anteriores.

## Capacidad

`python scripts/capacity_review.py --help` conserva la revisión individual y añade
`--expected-report-sha256 sha256:…` como vínculo opcional con los bytes originales.

`python scripts/capacity_compare.py --help` requiere dos informes completos de la
mezcla de 50 repartidores, sus huellas SHA256 e imágenes esperadas por separado,
duración mínima, p95 máximo y variación porcentual máxima explícitos. La mezcla,
duración y cadencia deben coincidir. El resumen distingue diferencias por endpoint
y por ronda; no diluye una ronda lenta en el p95 conjunto. Una línea base de cero
con candidato positivo no tiene porcentaje finito y no supera el límite local.

Dos runners distintos pueden producir tiempos distintos aunque el código sea el
mismo. La comparación no prueba causalidad, igualdad de hardware ni significancia
estadística. Los objetivos son del laboratorio; SLO y capacidad productiva quedan
pendientes de aceptación y del servidor definitivo.

## Recuperación

`python scripts/recovery_review.py --help` requiere el informe completo, su huella,
las imágenes API/web observadas y los SHA256 de `database.dump` y `uploads.tar.gz`.
Comprueba evidencia de tablas/documentos/roles, conservación del origen, ausencia
de errores, cierre, UTC y suma de fases. Un tiempo situado en el límite de precisión
del objetivo se conserva como incierto. No ejecuta una restauración ni descarta copias.

`python scripts/recovery_compare.py --help` exige restauraciones de los mismos
archivos y cantidades, con imágenes independientes para cada intento. Presenta la
diferencia total y por fase. Los hashes esperados deben proceder de la copia y la
observación original; extraerlos del mismo informe no constituye verificación externa.

CI revisa también su recuperación real con un objetivo **local de 600 segundos**.
Las imágenes y hashes se observan antes de restaurar, y el informe original se
conserva antes de evaluar el resultado. Este umbral no es un acuerdo RTO productivo.

## Resumen del panel

En `/manager` y `/operator`, espera la consulta y pulsa «Descargar resumen JSON».
El archivo diferencia actividad del período y estado actual. No contiene destinos,
coordenadas, identificadores, usuarios o importes; tampoco confirma pagos o aceptación.
Puede acompañar las observaciones de una prueba manual. El CSV diario se mantiene.

Actualizar, cambiar de período o de sesión invalida la consulta anterior. La descarga
no consulta otra vez al servidor. Si falla, aparece el modal central; la preparación
correcta produce un aviso informativo inferior. Comprueba el guardado del archivo.

Los informes JSON y las comparaciones conservan expresamente los indicadores de
autenticidad y producción sin acreditar. No elevan automáticamente el 63% actual.
