# Preparar una reversión de imágenes sin desplegar

`scripts/rollback_plan.py` prepara un documento de revisión para volver a las
imágenes de otra versión. No ejecuta kubectl, Git, Docker, consultas de red,
migraciones ni operaciones sobre base de datos o documentos. No aplica el plan.

Entradas: los manifiestos de imágenes publicados actual y anterior, el plan
actual aprobado, repositorio, entorno y dominio. Ambas versiones requieren SHA
completo y referencias GHCR del repositorio fijadas por digest. Se rechazan tags
mutables, registros ajenos, mismo commit y cambios que no modifican ninguna imagen.
Un componente puede conservar su digest mientras cambia el otro.

El plan actual debe coincidir exactamente con el que genera la plantilla vigente
para esa versión, entorno y dominio. Un plan extraído de un clúster contiene
metadatos adicionales y no sustituye al plan aprobado. Se rechazan drift de
imágenes, sidecars, initContainers, cambios de secretos, permisos, namespace,
variables o recursos. La comparación canónica distingue booleanos de números.

El resultado conserva toda la configuración actual y cambia únicamente las
imágenes de los contenedores backend y frontend. Incluye hashes SHA256 del plan
actual y objetivo, diferencias de imágenes y las comprobaciones operativas aún
requeridas. La copia de las entradas permanece intacta.

```sh
python scripts/rollback_plan.py \
  --repository corporacionbethelst-ux/Delivery_360-DEV \
  --environment staging --host staging.example.invalid \
  --current-images current-images.json \
  --previous-images previous-images.json \
  --current-plan staging-approved.json \
  --output rollback-review.json
```

El archivo de salida debe ser nuevo: no se sobrescriben archivos ni se siguen
symlinks de entradas. Se leen archivos JSON regulares de hasta 1 MiB por entrada,
sin claves duplicadas, NaN ni Infinity. Si falla la validación, no se crea salida.
Los errores del CLI omiten rutas, cuerpos y mensajes privados. Un fallo de escritura
puede dejar un archivo incompleto: no usarlo como plan aprobado; verificar JSON y
sus hashes antes de revisarlo. El comando no promete recuperación ante fallo del disco.

## Lo que el documento no certifica

Los campos `publication_verified`, `database_compatibility_verified`,
`application_deployed` y `database_reverted` permanecen falsos. Validar la forma de
un digest no prueba que la imagen exista ni que el commit objetivo sea anterior.
Las versiones y artefactos deben cotejarse con su CI, publicación y orden de Git.
El documento no contiene una afirmación de compatibilidad binaria o de datos.

Antes de realizar una reversión real se necesita:

1. Verificar publicación, CI y digests de ambas versiones, y que el objetivo sea
   una revisión aceptada del historial esperado.
2. Revisar compatibilidad del backend anterior con el esquema, datos,
   documentos y protocolos actuales. No ejecutar downgrade Alembic como parte
   de una reversión de imágenes ni restaurar un respaldo sobre datos activos.
3. Tener respaldo y un ensayo de restauración con RPO/RTO aceptados. Una reversión
   de imágenes no recupera escrituras ni revierte transacciones financieras.
4. Ensayar primero el mismo cambio en staging con aceptación funcional.
5. Verificar contexto, namespace, TLS, secretos y almacenamiento de destino con
   los controles existentes. El documento conserva las referencias actuales.
6. Tras el cambio autorizado, comprobar rollout, readiness, observación por
   proceso y aceptación de órdenes, OTP, finanzas y documentos. Si falla la salud,
   detener la actuación y evaluar la recuperación con el responsable.

Estos son requisitos para una actuación futura, no confirmaciones solicitadas
para generar el documento ni pasos que este comando ejecute.

## Evidencia automatizada

CI genera dos ejemplos sintéticos de revisión, staging y producción, y valida
los planes objetivo contra el esquema Kubernetes 1.34 estricto. El artefacto
`rollback-review-examples` conserva ocho JSON: imágenes actual/anterior y, por
entorno, plan actual, revisión y plan objetivo. Los ejemplos no son versiones
publicadas ni pruebas de un clúster real. Las pruebas unitarias cubren preservación
de configuración y entradas, privacidad, drift, tipos, límites y errores de CLI.

Siguen pendientes servidor/dominio definitivos, compatibilidad de cada versión,
staging y ensayo de reversión en la infraestructura elegida. No se declara una
reversión productiva probada ni capacidad certificada.

## Evidencias de publicación e historial de la entrega 190

`scripts/rollback_release_review.py` coteja exportaciones completas de workflow,
jobs y artefactos y comprueba ascendencia local antes de preparar la revisión.
No descarga ni autentica esos documentos. Conserva `publication_verified=false`
y los controles operativos pendientes; no aplica el resultado. Ver
EVIDENCIAS_PUBLICACION.md para límites, formato, origen de archivos y ejemplos.
