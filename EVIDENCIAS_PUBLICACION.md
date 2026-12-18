# Cotejo offline de publicación e historial para una revisión de reversión

La revisión de la 189 conserva configuración y cambia imágenes por digest. El
nuevo `scripts/rollback_release_review.py` añade cotejo de exportaciones de GitHub
y comprobación de ascendencia con objetos Git locales antes de preparar el plan.
No consulta GitHub, el registro ni un clúster. No despliega ni revierte datos.

## Entradas y comprobaciones

Para cada versión se requieren cuatro archivos: el workflow run exportado, la
lista completa de jobs con todos sus intentos, los metadatos del artefacto
`release-images` y su ZIP original. Además se indican las revisiones completas,
repositorio, entorno, dominio, directorio Git local y plan actual aprobado.

El run debe ser un push completado y aprobado de `.github/workflows/ci-cd.yml`,
del repositorio y revisión esperados. Producción exige main; staging acepta main
o develop. Se exige historial de jobs completo: `total_count` debe coincidir con
las filas reunidas de todas las páginas. Todos los registros deben pertenecer al
mismo run y SHA, con identificadores enteros y sin duplicados.

Se selecciona el último intento de cada uno de los 17 jobs conocidos. Un éxito
anterior no oculta un intento posterior fallido. Una repetición aprobada puede
conservar los éxitos anteriores de otros jobs. Se rechazan páginas antiguas,
intentos futuros, jobs inesperados, incompletos o saltados. Los pasos de registro
de digests y verificación de inventarios publicados deben estar aprobados.

El artefacto debe pertenecer al mismo run y SHA, llamarse release-images y no
estar expirado. Se coteja su SHA256 con los bytes del ZIP; no basta un nombre o un
tag. El ZIP se analiza desde los mismos bytes cuyo hash se verificó, sin reabrir
el archivo y aceptar cambios posteriores a la lectura. Solo se admite un manifiesto acotado con repositorio, revisión y dos imágenes
GHCR por digest coincidentes. Se rechazan symlinks, rutas inseguras, JSON ambiguo,
archivos adicionales y cuerpos demasiado grandes. Metadatos JSON tienen límite
de 1 MiB por archivo; ZIP de 1 MiB y manifiesto descomprimido de 32 KiB.

El historial se comprueba con Git local: ambas revisiones deben ser objetos
commit distintos, y la versión objetivo debe ser ancestro de la actual. El
comando no hace fetch, checkout ni cambios de configuración. Aísla las variables
Git que podrían redirigir el repositorio, desactiva reemplazos y lazy fetch,
y rechaza configuraciones promisor/partial-clone antes de consultar objetos.
Cada comando Git tiene un timeout de diez segundos; no se reintenta.

## Uso

Las exportaciones deben obtenerse de la conexión GitHub autorizada y conservarse
con sus bytes originales. Para jobs, reunir **todas** las páginas solicitadas con
`filter=all` en un objeto `{ "total_count": N, "jobs": [...] }`. No usar una lista
parcial ni confundir el SHA de un merge temporal de PR con el de un push a main.
El generador valida los archivos recibidos; no descarga ni autentica su origen.

```sh
python scripts/rollback_release_review.py \
  --repository corporacionbethelst-ux/Delivery_360-DEV \
  --current-revision SHA_ACTUAL_COMPLETO --target-revision SHA_OBJETIVO_COMPLETO \
  --git-directory /ruta/al/checkout \
  --environment staging --host staging.example.invalid \
  --current-plan staging-approved.json --output rollback-evidence-review.json \
  --current-run current-run.json --current-jobs current-jobs.json \
  --current-artifact current-artifact.json --current-archive current-release.zip \
  --target-run target-run.json --target-jobs target-jobs.json \
  --target-artifact target-artifact.json --target-archive target-release.zip
```

La salida debe ser nueva. Se conserva la protección de archivos existentes de la
189; los fallos de validación o Git no generan informe parcial. El error del CLI
es fijo y no reproduce rutas, mensajes del proceso ni documentos privados. Un
fallo de escritura puede dejar salida incompleta: verificar JSON y hashes antes
de usar un documento. No hay garantía de recuperación frente a fallos del disco.

## Alcance de la evidencia

`saved_publication_evidence` conserva únicamente identificadores, digests,
conteos y hashes canónicos de los documentos. No copia mensajes, URLs ni campos
arbitrarios del run. `local_history` informa el resultado de ascendencia local.
La configuración del plan sigue preservada y se cambian exclusivamente imágenes.

`publication_evidence_consistent=true` significa que los documentos concuerdan.
**No autentica documentos editados o fabricados.** Por ello se mantienen falsos
`external_source_authenticity_verified`, `live_registry_verified`,
`cache_exports_verified` y el campo general `publication_verified` de la revisión.
El cotejo de origen, registro vivo y caché sigue separado; el CI aprobado de una
imagen no demuestra que una exportación opcional de caché se completara.

También permanecen pendientes compatibilidad de datos/documentos, ensayo de
restauración, RPO/RTO, staging, contexto, TLS, storage y aceptación funcional. No
se automatiza un downgrade de base ni se declara una reversión productiva segura.

CI conserva dos ejemplos sintéticos y su historial Git reconstruible, con trece
JSON y dos ZIP, bajo `publication-evidence-examples`. Valida los planes objetivo
contra Kubernetes 1.34 estricto. Los documentos de esos ejemplos no son evidencia
de publicaciones reales ni de un entorno desplegado.

## Captura reproducible de la entrega 191

`scripts/capture_release_evidence.py` obtiene los cuatro archivos con consultas
GET de GitHub acotadas, reúne todas las páginas y comprueba que el run no cambie
durante la captura. Su salida se usa con esta revisión sin alterar sus flags.
No firma el paquete ni certifica la autenticidad futura de archivos guardados.
Requisitos, límites y ejemplos en CAPTURA_PUBLICACION.md.
