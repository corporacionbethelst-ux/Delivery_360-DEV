# Comprobar paquetes guardados antes de preparar una reversión

`scripts/captured_release_review.py` añade dos operaciones offline compatibles
con las capturas de la 191. `check` comprueba el paquete y genera un resumen;
`review` comprueba dos paquetes y prepara la revisión de imágenes conservando
los controles de publicación, historial y configuración de las entregas previas.
No consulta GitHub, registros o clústeres. No despliega ni modifica datos.

## Comprobación

```sh
python scripts/captured_release_review.py check \
  --repository corporacionbethelst-ux/Delivery_360-DEV \
  --revision SHA_COMPLETO --environment production \
  --packet evidencia-actual --output comprobacion-actual.json
```

La carpeta debe contener exactamente `capture.json`, `run.json`, `jobs.json`,
`artifact.json` y `archive.zip`. Se rechazan carpetas y archivos symlink,
elementos adicionales y archivos ausentes. Cada lectura se limita a 1 MiB.
No se extrae el ZIP ni se consultan rutas del manifiesto: los nombres admitidos
son fijos.

El programa lee una vez cada archivo y coteja sus bytes con los cuatro hashes
del resumen. Después valida JSON y manifiesto ZIP con los controles de la 190,
incluido el digest original del artefacto. Recalcula identidades y conteos; no
acepta claves nuevas, tipos ambiguos, transporte desconocido ni afirmaciones de
certificación o despliegue. La comparación canónica distingue booleanos,
enteros y flotantes.

El resumen conserva identidades, hashes, transporte declarado y consistencia.
No copia campos arbitrarios. Vincula también el SHA256 de los bytes de
`capture.json` usados en la lectura.

## Revisión de dos paquetes

```sh
python scripts/captured_release_review.py review \
  --repository corporacionbethelst-ux/Delivery_360-DEV \
  --current-revision SHA_ACTUAL_COMPLETO --target-revision SHA_OBJETIVO_COMPLETO \
  --current-packet evidencia-actual --target-packet evidencia-objetivo \
  --git-directory /ruta/al/checkout \
  --environment staging --host staging.example.invalid \
  --current-plan staging-approved.json --output revision-paquetes.json
```

La revisión usa los mismos bytes verificados y no vuelve a abrir los paquetes
originales. La copia temporal del ZIP se elimina al terminar. Un cambio posterior
de entrada no cambia lo que se comprueba. Es una instantánea de lectura, sin
bloquear ni certificar cambios futuros del disco.

Se conservan la ascendencia local de commits distintos, Git sin fetch ni cambios
de configuración, el rechazo de drift y el cambio exclusivo de imágenes por
digest. El plan aprobado y los requisitos operativos anteriores siguen vigentes.
`captured_packets` conserva ambos resúmenes dentro de la revisión resultante.

La salida debe ser nueva y estar fuera de ambos paquetes de entrada, para no
añadirles archivos que invaliden su formato. Se valida todo antes de escribirla y se rechazan
archivos y symlinks existentes. El error del CLI es fijo y omite rutas, cuerpos
y excepciones privadas. Un fallo de disco puede dejar salida incompleta:
verificar JSON y hashes antes de usarla.

## Alcance

`packet_files_consistent=true` y `publication_evidence_consistent=true` indican
que los archivos leídos concuerdan. **No autentican un paquete cuyo contenido y
resumen se editen coherentemente.** El transporte es una declaración guardada,
no una observación nueva de red. `saved_files_authenticity_certified`, registro
vivo, caché, despliegue y reversión de datos permanecen falsos. También siguen
falsos `publication_verified` y la compatibilidad de datos de la revisión.

No sustituyen firma externa, registro vivo, compatibilidad, staging, aceptación
o ensayos RPO/RTO en la infraestructura elegida. No automatizan downgrade ni
restauran una base activa. Ver REVERSIÓN_OFFLINE.md y EVIDENCIAS_PUBLICACION.md.

CI conserva dos paquetes sintéticos, dos comprobaciones y dos revisiones con
planes e historial Git: diecisiete JSON y dos ZIP en `checked-capture-examples`.
Diez recursos se validan contra Kubernetes 1.34 estricto. El lector de prueba
declara ausencia de captura de red. Los 32 contratos nuevos incluyen Git real,
corrupción, tipos, privacidad, salidas exclusivas y cambios después de la lectura.
