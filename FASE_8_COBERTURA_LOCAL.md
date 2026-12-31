# Fase 8: cobertura explícita y acceso activo a evidencias locales

Base: fase 7 integrada por PR #501, main 5a18b228951f3579b1858452bfee0e79330d26b1.
Su CI fuente y publicación se verifican antes de integrar este bloque. El cierre
del PR de fase 8 registra los resultados efectivos y el merge real.

## Problema y comportamiento

Una matriz de informes muestra lo recibido, pero no identifica por sí sola
qué dispositivo/navegador/rol habitual falta probar. Una selección conforme
no acredita cobertura del equipo que todavía no entregó ningún informe.

En /manager/admin/review, después de aplicar una matriz revisada, el panel
«Comprobar la cobertura esperada» permite definir hasta veinte objetivos.
Cada uno fija criterio local, equipo, navegador y rol Gerente/Superadmin.
No se generan objetivos automáticamente ni se declara cobertura por una
lista vacía. Operación, interfaz y finanzas requieren al menos un objetivo
cada una para preparar una revisión conjunta.

La comparación conserva:

- Misma revisión Git completa y los quince casos originales validados.
- Coincidencia de dispositivo/navegador normalizados solo en espacios exteriores ECMAScript,
  sin alterar mayúsculas ni inferir equivalencias entre navegadores.
- Coincidencia exacta de rol declarado; no acredita identidad ni autorización
  de la persona que generó el archivo.
- Todos los informes compatibles y su orden de origen. Un fallo prevalece
  sobre un bloqueo, un bloqueo sobre un conforme y un caso sin ejecutar
  mantiene cobertura parcial. No se elige automáticamente la última ronda.
- Objetivos sin informe y criterios sin objetivos siempre pendientes.
- Incidencias fuera del plan visibles y referenciadas por índice/caso, incluso
  cuando los objetivos compatibles figuran conformes. Impiden preparar el
  cierre responsable del criterio afectado. Reducir el plan no oculta fallos.
- Base verificada 23/35 (66%), con autenticidad, aceptación y cambios de avance
  siempre false. Solo se organiza evidencia declarada para revisión.

## Flujo y privacidad

1. Consolidar los JSON originales de una revisión, hasta veinte archivos de 64 KiB.
2. Abrir «Planificar cobertura local».
3. Agregar criterio, rol y textos de equipo/navegador usados en los originales.
   Definir los objetivos del negocio antes de interpretar la cobertura.
4. Revisar faltantes, conflictos e incidencias fuera del plan.
5. Descargar el plan privado para retomarlo y los resúmenes JSON/Markdown para
   compartir la cobertura sin notas, cuentas ni metadatos del equipo.
6. Conservar originales y orden de selección para seguir los índices de origen.
   Corregir y probar las incidencias; obtener la aceptación del responsable.

El plan JSON contiene dispositivos y navegadores declarados; debe conservarse
privado. Los resúmenes los omiten. Importar un plan revisa el archivo completo
antes de mostrar confirmación central: cancelar conserva los objetivos previos.
Una importación inválida conserva el plan actual. Retirar objetivos requiere
confirmación y no elimina informes ni archivos originales.

Los archivos permanecen en memoria de la pestaña. No se escriben rondas,
órdenes, finanzas ni porcentajes al backend. Errores y confirmaciones usan
modales centrales; los avisos mantienen las notificaciones existentes.

## Cuenta, sesión y selección

La frontera común incorpora una comprobación explícita de cuenta activa en las
rutas de aceptación y revisión. Las tareas de revisión también la exigen. La desactivación retira la pantalla privada y sus
portales; los callbacks antiguos tampoco pueden leer/exportar entre renders.
Se mantienen verificaciones de cuenta, rol, credenciales, desmontaje y selección.

Cambiar o retirar la matriz desmonta su plan. Un archivo que termina de leer
después de cambiar cuenta, selección o retirar objetivos no puede resucitar
una revisión obsoleta. El guard se verifica antes de crear el Blob y antes
del clic real de descarga. No se amplían roles autorizados.

## Revisión offline de originales

La herramienta exige hash esperado del plan y de cada informe, en el mismo
orden de los argumentos. Los hashes identifican bytes; no acreditan autoría.

    python scripts/acceptance_coverage.py \
      --plan plan-privado.json \
      --expected-plan-sha256 sha256:HASH_PLAN_64_HEX \
      --expected-report-sha256 sha256:HASH_INFORME_64_HEX \
      --expected-revision SHA_GIT_COMPLETO_40_HEX \
      --output-dir cobertura-nueva \
      informe-original.json

Para más informes, repetir --expected-report-sha256 en el orden de los archivos
y añadir sus rutas al final. Se valida todo antes de crear la salida. Se rechazan
duplicados, campos adicionales, revisiones incompatibles, planes vacíos,
objetivos repetidos, criterios de infraestructura y archivos fuera de límite.

La salida nueva 0700 contiene coverage.json, coverage.md e inputs.json,
creados de forma exclusiva con permisos 0600. inputs.json conserva hashes e
índices, sin rutas privadas. Los originales no se modifican ni sobrescriben.
Los errores omiten contenido y nombres de los archivos.

## Contrato de pruebas y límites

La revisión Python usa el mismo vocabulario de espacios exteriores que String.trim del navegador, también al detectar rondas repetidas. Se conservan los límites UTF-16 y se amplían sus casos compartidos.

Los dos lenguajes comparten diez escenarios de cobertura, incluidos equipos
ausentes, rol distinto, rondas parciales, bloqueos, conflictos e incidencias
fuera del plan. Se prueban límites UTF-16, veinte objetivos, esquema cerrado,
privacidad, deactivación, credenciales y retiros durante una lectura.

El recorrido existente de revisión añade tres controles por contexto, sin
nuevos logins: noventa controles y 42 capturas sobre el frontend de producción,
61 controles y 28 capturas con cuentas reales del laboratorio. Conserva los
24/16 resúmenes anteriores y 6/4 de capacidad; añade 18/12 descargas de cobertura
(plan privado, JSON y Markdown). Coteja resúmenes completos con Python sobre
los bytes originales y conserva las 28 tablas protegidas. Son requisitos del
recorrido; el cierre del PR registra la ejecución efectiva.

La revisión de evidencias sobre producción se ejecuta antes del lote completo
con límite propio de cinco minutos para recibir errores de esta pantalla antes.
Se conserva una sola ejecución, el resto del lote y el límite previo de cuarenta
minutos del job. Los selectores declaran nombres accesibles explícitos.

No se cambian los cincuenta escenarios nativos, sus ventanas, cuotas o tiempos.
La guía funcional de fase 7 mantiene 60/61 controles y 36 capturas. Permanecen
ambos ensayos de cincuenta repartidores/900 segundos; combinado con quince
órdenes y treinta tareas SLA, p95 global por endpoint <= 1000 ms.

La fase 8 no sustituye la aceptación humana ni el servidor definitivo, que aún
no existe junto con su dominio. Preparación **23/35 (66%)**, doce pendientes:
tres aceptaciones locales y nueve de infraestructura, seguridad, capacidad,
recuperación o proveedores. Ver AVANCE_FASE_8.md.

El entorno Cloud sigue sin conectividad operativa al preparar el bloque.
No se alteran checkout, stash, respaldos, imágenes, volúmenes ni contenedores
locales. GitHub conserva código e historial; la sincronización local queda
pendiente de disponer de ejecución.
