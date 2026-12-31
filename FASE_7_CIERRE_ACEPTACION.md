# Fase 7: organizar y cotejar el cierre de aceptación

Base: fase 6, PR #500, integrada en main. La publicación de esa revisión debe
completar sus controles y cotejos de imágenes antes de publicar este bloque.
El cierre del PR de fase 7 registra los SHA, CI, publicación previa y merge reales.

## Alcance técnico

El plan original contiene seis fases y doce criterios pendientes. Este bloque
transversal no añade criterios ni interpreta seis bloques técnicos como seis
aceptaciones de negocio. Refuerza su ejecución y revisión:

- Panel «Organizar los cierres pendientes» en /manager/admin/acceptance:
  seis grupos, responsables, evidencia requerida y orden de preparación.
- Tres revisiones locales: operación, dispositivos habituales y finanzas.
  Su estado procede de los quince casos de la misma ronda. Cada grupo requiere
  sus cinco casos conformes para estar listo para revisión responsable.
- Nueve revisiones de entorno/proveedores, que requieren evidencia externa.
  Las dependencias son una guía de preparación; no verifican automáticamente
  que haya servidor, TLS, staging, monitoreo o proveedores homologados.
- Filtros propios del panel, tarjetas adaptables y navegación a los casos
  existentes, sin crear rondas ni cambiar resultados ocultos por otros filtros.
- Descarga Markdown de los doce criterios, independiente de los filtros.
  Incluye revisión declarada, responsables y evidencia requerida. Omite
  observaciones, identidad de cuenta, dispositivo y navegador.
- Exportación protegida por la misma cuenta, rol activo y generación de
  credenciales de la ronda. Los errores mantienen el modal central y la
  información utiliza las notificaciones existentes.
- Revisión offline del JSON original, con revisión y hash esperados explícitos,
  vocabulario cerrado, directorio nuevo 0700 y archivos exclusivos 0600.
  No llama al backend, no activa proveedores y no modifica el informe original.
- Límites de texto compatibles entre JavaScript y Python: 120 unidades UTF-16
  para dispositivo/navegador y 500 para observaciones. Un carácter astral ocupa
  dos unidades. Se conservan el esquema v1, los controles y la compatibilidad
  con los catálogos históricos; no se amplían límites para aceptar entradas.

El modelo y Markdown del plan omiten datos privados de la declaración; no son
una anonimización universal del archivo JSON original. Ese original conserva
sus observaciones e identidad y debe mantenerse privado.

## Uso local

1. Iniciar sesión como Gerente o Superadmin y abrir /manager/admin/acceptance.
2. Identificar revisión, dispositivo y navegador e iniciar una ronda.
3. Abrir el plan y filtrar cierres locales o de entorno/proveedores.
4. Ejecutar los recorridos existentes y documentar fallos o bloqueos.
5. Descargar el JSON privado y el plan de cierre para organizar la revisión.
6. Contrastar con el responsable los resultados y la evidencia; una declaración
   de conformidad no aprueba el criterio ni cambia el porcentaje productivo.

El plan descargado no sustituye el informe JSON ni acredita su autenticidad.
Los informes antiguos válidos conservan su base declarada; el plan usa siempre
el catálogo vigente para mostrar los criterios todavía pendientes.

## Revisión offline reproducible

Usar una copia privada del JSON original y suministrar la revisión completa
y el hash SHA-256 esperado de sus bytes, conservado por el revisor:

    python scripts/acceptance_closure.py informe.json \
      --expected-report-sha256 sha256:HASH_COMPLETO_DE_64_HEX \
      --expected-revision SHA_GIT_COMPLETO_DE_40_HEX \
      --output-dir cierre-nuevo

El hash comprueba identidad de bytes respecto del valor esperado. No acredita
autoría, aceptación humana ni instalación productiva. Se rechazan enlaces,
archivos no regulares, JSON duplicado/no finito, campos desconocidos,
revisiones incompatibles, cambios de hash y resultados inconsistentes. Una
salida existente no se sobrescribe; los errores omiten el contenido privado.

La salida contiene closure.json y closure.md. Sus campos authenticity_verified,
acceptance_verified y changes_readiness permanecen false.

## Validación y límites

La regresión requiere pruebas unitarias de grafo, filas incompletas/duplicadas,
incidencias, privacidad, sesión y límites Unicode compartidos entre lenguajes.

El recorrido de navegador existente se amplía dentro de sus cuatro contextos
Gerente/Superadmin a 320/1280 px. Exige 60 comprobaciones sobre el frontend de
producción y 61 sobre cuentas reales del laboratorio, 36 capturas, cuatro
declaraciones parciales, cuatro planes de capacidad y cuatro planes de cierre.
Compara cada Markdown del navegador con la revisión Python del JSON original,
salvo su hora de exportación. Conserva las 30 tablas protegidas y prohíbe
escrituras de negocio. Los resultados efectivos deben constar en el CI del PR;
estos números describen el contrato de prueba, no una ejecución ya aprobada.

No se añaden logins ni escenarios al resumen de 50 pruebas nativas. Se conservan
cuotas, ventanas independientes y límites de tiempo. El objetivo permanece:
50 repartidores, 900 segundos, 15 ciclos completos y 30 tareas SLA; p95 global
por endpoint <= 1000 ms. Debe repetirse sobre el servidor definitivo.

No hay servidor ni dominio confirmados. Faltan aceptación humana, infraestructura,
revisión de seguridad, hardware, monitoreo, RPO/RTO y restauración definitiva,
selección/configuración y homologación de proveedores habilitados.
La base permanece **23/35 (66%)**, con **12 criterios pendientes**.

Cloud no está operativo: no se altera el checkout local, stash, imágenes,
volúmenes ni contenedores. GitHub y Actions registran las verificaciones e
integración; la sincronización del checkout local queda pendiente de reconexión.

Ver AVANCE_FASE_7.md y PLAN_FASES_PRODUCCION.md.
