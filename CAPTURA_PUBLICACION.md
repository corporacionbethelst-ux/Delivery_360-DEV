# Capturar una publicación de GitHub para revisión offline

`scripts/capture_release_evidence.py` reúne los cuatro archivos que necesita la
revisión de la entrega 190. Reduce la selección manual de runs, páginas y ZIP.
No usa Docker, kubectl, Git local, SQL ni proveedores de pagos. No despliega.

## Preparación y uso

Requiere Python 3.11 o posterior y GitHub CLI `gh` ya autenticado en github.com
con lectura de Actions para el repositorio. Se prueba en Linux/Ubuntu; en Windows
usar WSL. El colector utiliza pipes POSIX y no abre un inicio de sesión interactivo.
No poner tokens en argumentos ni adjuntarlos a incidencias o capturas.

El directorio padre debe existir. La carpeta de salida debe ser nueva, aunque
una carpeta existente esté vacía. No se sobrescriben archivos ni directorios.

```sh
python scripts/capture_release_evidence.py \
  --repository corporacionbethelst-ux/Delivery_360-DEV \
  --revision SHA_COMPLETO_DE_MAIN --run-id ID_DEL_CI_PUSH_APROBADO \
  --environment production --output evidencia-actual
```

Repetir para la versión objetivo usando sus propios SHA, run y carpeta. Staging
acepta publicaciones de main o develop; producción exige main. Una ejecución de
PR, incluido su merge temporal, no sustituye a un push publicado.

Si el cliente puede consultar la API pero su conexión rechaza la descarga
binaria, descargar el **ZIP original** mediante el conector GitHub autorizado y
añadir `--archive /ruta/al/ZIP-original.zip`. Es una opción explícita: el comando
no cambia de método ni elude un error de descarga automáticamente. El archivo
debe ser regular, sin symlink y de hasta 1 MiB; se lee una sola vez. También se
coteja por SHA256 con el artefacto recién consultado y se analiza desde esos bytes.
No se acepta un ZIP distinto ni se omiten comprobaciones del historial o run.

La carpeta resultante contiene:

| Archivo | Contenido |
| --- | --- |
| run.json | Respuesta original del run seleccionado |
| jobs.json | Historial completo reunido con `filter=all` |
| artifact.json | Metadatos del único artefacto release-images activo |
| archive.zip | Bytes originales del ZIP, cotejados por SHA256 |
| capture.json | Identificadores, transporte y hashes de esos cuatro archivos |

Los primeros cuatro archivos se pasan directamente a
`scripts/rollback_release_review.py` con los flags `--current-*` y `--target-*`
documentados en EVIDENCIAS_PUBLICACION.md. La captura no comprueba ascendencia
Git; esa comprobación continúa en la revisión offline.

## Controles de captura

El comando solo solicita endpoints GET de GitHub para el repositorio, run,
historial y artefacto indicados. Fija el host github.com y desactiva prompts.
La autenticación y las redirecciones de descarga las administra GitHub CLI;
el programa no extrae ni imprime su token. Errores privados del proceso, rutas y
cuerpos de respuestas no se reflejan en el error fijo del colector.

Se comprueban SHA completo, origen, workflow, rama, evento push y aprobación
antes de reunir páginas. Cada página debe conservar su total; se rechazan
historiales incompletos, duplicados y últimos intentos fallidos. Se limita a
cinco páginas de hasta cien filas por colección. La captura exige un único
release-images activo y el ZIP debe corresponder a su digest, run y revisión.
Al terminar se vuelve a consultar el run: un cambio de intento, SHA, origen,
rama, estado o conclusión invalida el paquete.

Cada respuesta y el ZIP tienen un límite real de 1 MiB; el historial combinado
tiene también 1 MiB. stderr se limita a 16 KiB. Ambos pipes se drenan sin esperar
a que termine el proceso; cada comando tiene un único plazo de treinta segundos.
Ante exceso o timeout se termina y recoge únicamente el proceso iniciado. No se
reintenta automáticamente ni se cambia a otro run o artefacto.

Todos los datos se validan antes de crear la carpeta definitiva. Se conservan
los límites del manifiesto, JSON sin claves duplicadas ni valores no finitos,
identidades y controles de la 190. La carpeta nueva se crea con permisos 0700;
las respuestas pueden incluir metadatos privados del repositorio. No compartirla
sin revisar su contenido. El resumen omite esos campos arbitrarios.

`capture.json` se escribe al final. Un error de disco puede dejar una carpeta
nueva incompleta; no usarla ni tratarla como una captura aprobada. Verificar la
presencia del resumen y sus cuatro hashes. El comando no garantiza recuperación
frente a fallos del sistema de archivos y nunca reemplaza una carpeta existente.

## Alcance y pruebas

`transport=gh-api` identifica el cliente de metadatos. Sin `--archive`,
`network_capture=true` registra la captura completa por ese cliente.
Con un ZIP aportado, `archive_source=supplied-file`,
`network_metadata_capture=true`, `network_archive_capture=false` y
`network_capture=false` distinguen ambos orígenes. **No son una firma ni certifican archivos
guardados contra ediciones posteriores.** Tampoco prueban disponibilidad futura
del artefacto o del registro. Por ello `saved_files_authenticity_certified`,
`live_registry_verified`, `cache_exports_verified`, `application_deployed` y
`database_reverted` permanecen falsos. Los hashes detectan cambios frente al
resumen conservado; no autentican un paquete cuyo contenido y resumen se editen.

CI usa un lector inyectado de prueba sin red ni credenciales. Sus paquetes dicen
`transport=injected-test-reader` y `network_capture=false`. El artefacto
`captured-publication-examples` conserva dos paquetes, sus objetos Git y dos
revisiones staging/producción: quince JSON y dos ZIP. No son publicaciones reales.
Diez recursos se validan contra Kubernetes 1.34 estricto.

Los 38 contratos nuevos cubren integración con historial Git real, páginas,
intentos, archivos, límites de ambos pipes, procesos recogidos tras timeout,
privacidad, salida exclusiva y errores de disco. Continúan pendientes origen
autenticado de archivos conservados, registro vivo, compatibilidad, staging,
RPO/RTO, infraestructura y aceptación. Ver REVERSIÓN_OFFLINE.md.

## Comprobar archivos guardados antes de revisarlos

La entrega 192 añade `scripts/captured_release_review.py`: comprueba los cuatro
hashes del paquete y la coherencia de `capture.json`, y puede revisar dos paquetes
desde los mismos bytes leídos. No autentica el transporte declarado ni altera
los controles o flags anteriores. Ver PAQUETES_PUBLICACION.md.
