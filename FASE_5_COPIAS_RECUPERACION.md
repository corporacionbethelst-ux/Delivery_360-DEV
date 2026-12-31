# Fase 5: copias y recuperación

Base: fase 4 integrada mediante PR #498. Su CI y publicación se verifican antes
de este bloque; el cierre del PR de fase 5 registra fuente, pruebas y merge reales.

## Bloque técnico

- Validación de respaldo por descriptores, sin seguir enlaces ni esperar FIFOs.
  Se comprueban archivos regulares, límites, estabilidad durante la lectura,
  claves JSON duplicadas, hashes, tamaños declarados y metadatos.
- Archivo gzip/tar acotado también después de descomprimir; rutas, tipos,
  permisos, propietarios y conflictos entre archivos/directorios rechazados.
- Restauración desde los mismos bytes validados, sin volver a abrir las rutas
  para PostgreSQL, documentos o modo nativo. Digest independiente opcional del
  manifiesto antes de crear recursos; usado obligatoriamente por el ensayo CI.
- Los respaldos nuevos conservan una ventana de captura UTC y duración monotónica.
  Los anteriores siguen compatibles; sin fechas, su antigüedad es desconocida.
- Revisión conservadora de antigüedad desde el comienzo de captura hasta una
  referencia UTC explícita. No usa mtime ni mide transacciones perdidas.
- Siete fallos probados sobre copias temporales: bytes de base/documentos,
  clave JSON duplicada, tamaño incorrecto, enlace, FIFO y gzip truncado aun
  recomputando su hash. Se verifica que el original permanece intacto.
- El ensayo real conserva restauración de DB/documentos, restricciones de roles,
  navegador, historia protegida, cierre de contenedores propios y volúmenes retenidos.

## Objetivos y aceptación

Se solicitó al negocio definir RPO y RTO. Hasta recibir valores explícitos,
no hay objetivo productivo aprobado. El límite local previo de 600 segundos
sigue siendo referencia de ingeniería del CI, sin sustituir un RTO de incidente
que incluya detección, decisión, provisión, recuperación y validación.

recovery.production-drill sigue **0/1**. Falta acordar los objetivos, disponer
de infraestructura definitiva y medir un ejercicio autorizado con origen
preservado, copias independientes, responsables y evidencia revisada.

El usuario confirmó que no tiene servidor/dominio. No se instala un servicio
de copias, no se programa ni elimina respaldos y no se toca el checkout local.
La preparación productiva permanece **23/35 (66%)**, con doce criterios externos.

Ver infrastructure/recovery/README.md, RECUPERACION_LOCAL.md y AVANCE_FASE_5.md.
