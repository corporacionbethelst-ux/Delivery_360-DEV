# Fase 9: correcciones declaradas y CI de revisiones vigentes

Base: fase 8 integrada por PR #502, main f1764aab7329d9000ea9144ce620801f98d72938.
Su CI fuente y publicación deben verificarse antes de integrar este bloque.
El cierre del PR registra los resultados de la fuente final, artefactos y merge.

## Problema y alcance

La matriz conserva fallos de los informes recibidos, pero una nueva prueba
necesita mostrar qué se corrigió sin borrar el original ni ocultar regresiones.
En /manager/admin/review, «Revisar correcciones conservando los originales»
compara dos JSON originales de aceptación, con sus revisiones Git esperadas.

Se comprueban los quince casos completos de cada original, esquema v1,
catálogos históricos admitidos, cuentas/roles declarados y totales coherentes.
Se exige el mismo rol, dispositivo y navegador declarados, normalizando solo
espacios exteriores como ECMAScript. Puede cambiar la cuenta declarada:
la comparación informa únicamente si coincide, sin exportar sus identificadores.

La ronda posterior debe tener un inicio distinto y posterior al inicial, y
no anterior a la exportación del primer informe. La cronología sigue siendo
declarada: no prueba cuándo se ejecutó realmente una acción. Se admiten dos
revisiones Git distintas o una nueva ronda de la misma revisión; ambas se fijan
explícitamente. Una reexportación de la misma ronda no sirve como nueva prueba.

## Estados y aceptación

- Fallo/bloqueo anterior seguido de conforme: corrección declarada.
- Conforme anterior seguido de fallo/bloqueo: regresión declarada.
- Un caso sin ejecutar después permanece sin nueva prueba, incluso si antes falló.
- Se conservan fallos, bloqueos, nuevos conformes y conformes mantenidos.
- Los contadores incluyen incidencias anteriores pendientes y nuevas incidencias.
- Preparar revisión responsable exige los quince casos posteriores conformes;
  cada criterio local conserva sus cinco casos.

No se reemplaza la matriz ni se elimina una incidencia histórica. El informe
permite revisar ambos originales y explicar una nueva selección de rondas.
No autentica personas, dispositivos ni resultados. authenticity_verified,
acceptance_verified y changes_readiness permanecen false; la base sigue 23/35.

## Flujo local y privacidad

1. Abrir el panel de comparación en /manager/admin/review.
2. Indicar revisión Git anterior/posterior y seleccionar ambos originales privados.
3. Revisar la confirmación central y mostrar la comparación declarada.
4. Filtrar pendientes, correcciones o regresiones. Las descargas JSON/Markdown
   conservan los quince casos y las referencias de ambos originales.
5. Revisar con los responsables la evidencia y repetir los casos pendientes.

Los archivos se leen completos, de forma acotada a 64 KiB por original, en
memoria de la pestaña. Se identifican los bytes UTF-8 originales con SHA-256
mediante WebCrypto, incluyendo formato JSON y espacios; no se calcula la huella
sobre un JSON normalizado. Una conexión HTTPS o localhost es necesaria.
No hay envío al backend, escritura de negocio ni persistencia de originales.

Los resúmenes omiten notas, cuentas, dispositivo, navegador y nombres de archivo.
Conservan revisión, hash, esquema e instantes declarados para seguir los originales.
Estos datos no constituyen anonimización universal ni acreditan autoría.

Retirar la comparación requiere confirmación; cancelar conserva su estado.
Cambiar de cuenta, rol, credenciales, desactivar la cuenta o retirar una lectura
pendiente impide publicar resultados obsoletos. Las descargas validan su guard
antes del Blob y antes del clic real. El límite de lectura permanece en cinco
segundos; no se amplían roles ni umbrales.

## Verificación offline

    python scripts/acceptance_retest.py \
      --before anterior.json --after posterior.json \
      --expected-before-revision SHA_ANTERIOR_40_HEX \
      --expected-after-revision SHA_POSTERIOR_40_HEX \
      --expected-before-sha256 sha256:HASH_ANTERIOR_64_HEX \
      --expected-after-sha256 sha256:HASH_POSTERIOR_64_HEX \
      --output-dir correcciones-nuevas

Los hashes esperados identifican los bytes leídos, sin acreditar autenticidad.
Se validan ambas entradas antes de crear una salida nueva 0700. retest.json
y retest.md se crean exclusivamente con permisos 0600. No se siguen enlaces,
se sobrescriben salidas ni modifican originales. Errores de revisión omiten
contenidos y nombres privados.

## CI y pruebas

Las dieciséis transiciones entre estados se comparten entre JavaScript/Python.
Se prueban cronología, contexto, revisiones, identidad de bytes, límites,
esquemas anteriores, privacidad y retiros durante lecturas y exportaciones.

El recorrido existente de evidencias exige 108 controles/48 capturas sobre
producción y 73 controles/32 capturas con cuentas reales del laboratorio.
Mantiene descargas previas y añade 12/8 resúmenes de correcciones. Compara las
huellas observadas por navegador y los JSON/Markdown con la revisión Python de
los originales, conservando las 28 tablas protegidas. Son requisitos del
recorrido; el cierre del PR registra la ejecución efectiva.

Se mantiene la ejecución adelantada, una vez, de esa revisión, sus cinco
minutos, cuarenta minutos del job frontend y 92 minutos del laboratorio.
La guía funcional conserva 60/61 controles y 36 capturas. Permanecen los
cincuenta escenarios nativos y ambos ensayos de cincuenta repartidores/900 s,
quince órdenes/treinta tareas SLA en el combinado, p95 global por endpoint
<= 1000 ms; no se acredita capacidad del servidor definitivo.

La concurrencia de GitHub se agrupa por workflow y número de PR para cancelar
solo ejecuciones sustituidas por otro head del mismo PR. Los eventos distintos
de pull_request usan un grupo propio por run_id y no cancelan publicaciones de
main, develop o tags. Un run cancelado no aprueba una fuente; el cierre exige
el CI completo del head vigente. El código y sus commits se conservan.

Todavía faltan servidor/dominio y aceptaciones responsables. Este bloque no
concede cierres externos: preparación **23/35 (66%)**, doce pendientes.
Cloud continúa sin ejecución disponible; checkout, stash, respaldos, imágenes,
volúmenes y contenedores locales no se alteran. Ver AVANCE_FASE_9.md.
