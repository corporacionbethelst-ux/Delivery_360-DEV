# Fase 3: preparación de infraestructura y seguridad

El usuario confirmó que aún no dispone de servidor ni dominio. Esta fase entrega
código de preparación y verificación del despliegue Kubernetes existente; no crea
un servidor, no compra dominios, no instala secretos y no ejecuta apply.
La aceptación productiva sigue requiriendo evidencia del entorno definitivo.

## Cambios técnicos

1. Cada uno de los cinco recursos y cada plantilla de pod declara la revisión Git
   completa. El plan mantiene imágenes por digest, namespaces separados y perfiles
   de seguridad existentes.
2. deployment_review.py compara el plan completo con el render esperado de las
   imágenes, repositorio, revisión, ambiente y host. Detecta recursos añadidos,
   cambios de credenciales, privilegios, imágenes, tipos o namespaces aunque el
   schema Kubernetes sea válido. JSON es acotado y rechaza claves duplicadas.
3. El informe liga el plan a sus bytes SHA-256 y al identificador declarado de
   publicación. En el workflow, select-run comprueba el último CI push exitoso y
   el repositorio/revisión antes de descargar las imágenes. La revisión offline,
   por sí sola, no comprueba GitHub, publicación ni el clúster.
4. El job apply vuelve a comparar plan, imágenes e informe con los inputs y con
   el hash independiente transmitido desde el job plan. Lo hace antes de cargar
   kubeconfig y contactar el clúster. Ambos jobs usan el SHA del workflow para
   sus herramientas de control y no conservan credenciales Git.
5. Los GET de preflight y todos los dry-run, apply, rollouts y lecturas posteriores
   fijan explícitamente el contexto. Las operaciones namespaced también fijan su
   namespace. Cambiar current-context después de la comprobación no redirige esos
   comandos. Los preflights no son transaccionales.
6. Kubeconfig se carga solo en su paso, con base64 estricto y máximo 1 MiB
   decodificado. Usa un archivo temporal único 0600 y limpieza final limitada a
   esa ruta. No sobrescribe archivos de nombre fijo ni aparece en artefactos.
7. deployment_status.py contrasta las dos imágenes por digest y revisión de
   recurso/pod, generación observada, réplicas listas/actualizadas/disponibles,
   namespace y ajustes controlados de seguridad y entorno. El informe público
   omite el objeto completo; la observación original no se publica.
8. public_deployment_probe.py solicita únicamente GET /login y
   /api/v1/auth/me del host revisado, mediante HTTPS con confianza y hostname
   verificados. Exige 200 HTML y 401 JSON con detalle, respectivamente; no sigue
   redirecciones, no reenvía cookies ni utiliza cuentas o credenciales.
   Cada operación de socket tiene timeout de 15 segundos y los cuerpos
   inspeccionados se acotan. No es una prueba autenticada ni demuestra por sí sola
   la revisión servida; se combina con la observación del rollout.
9. Solo se publican los informes saneados del rollout y de la frontera HTTPS.
   Los informes no conceden aceptación humana y un fallo posterior al apply
   no ejecuta rollback automático.

## Verificación

La suite de herramientas prueba sustitución de planes e informes, cambios de
serialización, permisos y limpieza real de archivos temporales, contexto fijado,
rollouts antiguos/parciales y endpoints incorrectos. Incluye un servidor HTTPS
local con CA efímera para comprobar confianza, rechazo de otro hostname y
redirecciones sin contacto externo. Esas claves solo existen durante la prueba.

Los ejemplos de CI deployment-readiness-examples usan digests sintéticos y un
run de ejemplo 123. Sus informes dicen cluster_checked=false y
production_accepted=false. No son releases aplicables ni resultados de staging.
El cierre del PR registra CI, pruebas efectivas, publicación previa y merge real.

## Procedimiento cuando exista infraestructura

- Definir servidor, dominio, capacidad, red, responsable y plataforma. La solución
  versionada usa Kubernetes 1.34 y NGINX; un VPS con Compose requiere un plan
  específico y sus propias pruebas, no aplicar estos manifiestos directamente.
- Preparar namespaces y contexto, DNS/ingress, almacenamiento, PostgreSQL/Redis,
  acceso GHCR, respaldos y recuperación. Producción conserva el requisito RWX.
- Configurar secretos por canal seguro, certificados confiables con al menos
  24 horas de vigencia y permisos mínimos. No pegarlos en chats, issues o informes.
- Configurar realmente las protecciones de rama y environments de GitHub.
- Generar y revisar el plan manual con apply=false. Comprobar el SHA publicado,
  ambos digests, host, namespace y hashes.
- Preparar esquema compatible, backup y rollback. Solo con autorización del
  responsable, usar apply=true, migrations_ready=true y la confirmación exacta
  del namespace. El workflow sigue siendo exclusivamente manual.
- Revisar rollout, observación de imágenes, TLS público, cuentas, OTP, cinco
  recorridos de operación y cinco de finanzas; validar dispositivos habituales.
- Registrar resultados saneados y aceptación responsable. La declaración
  migrations_ready no demuestra una migración ni la ejecuta.

La política actual de producción exige un subdominio de delivery360.com.
Un dominio diferente necesita un cambio explícito probado en TrustedHost y
configuración del despliegue; no se desactiva esa protección.

## Pendientes de cierre de fase

| Criterio | Evidencia necesaria | Estado |
|---|---|---|
| infrastructure.server-domain | Servidor/dominio reales, DNS y acceso autorizado | Pendiente |
| infrastructure.tls-secrets | TLS/secretos instalados y permisos comprobados | Pendiente |
| infrastructure.staging | Revisión desplegada y recorridos completos en staging | Pendiente |
| security.production-review | Revisión responsable de la configuración definitiva | Pendiente |

Código preparado no equivale a infraestructura instalada. Estos cuatro criterios
siguen 0/4; las aceptaciones humanas de fases 1 y 2 también siguen pendientes.
Cloud falló al arrancar; se conserva la copia local y la evidencia de pruebas
procede de GitHub Actions. No se tocaron sus respaldos, imágenes o volúmenes.

El plan offline de rollback actualiza únicamente las imágenes y sus anotaciones
exactas de revisión, conservando configuración, réplicas, secretos referenciados,
TLS, almacenamiento y probes. La comparación estricta del render sigue activa;
no se admiten anotaciones ajenas ni cambios de esquema como parte del rollback.

Se conserva la revisión offline de planes históricos que coincidan exactamente
con la plantilla anterior sin anotaciones de revisión: en ese formato se cambian
solo imágenes. Mezclas parciales de formatos y anotaciones ajenas se rechazan.
El nuevo flujo de despliegue genera y exige el plan con revisión ligada.

La evidencia del navegador conserva un archivo independiente por run_attempt,
retenido 30 días, antes de actualizar local-functional-browser-checks. El nombre
estable sigue representando el último intento, y los anteriores permanecen en
sus copias. Esto permite reintentar trabajos sin colisiones ni ocultar fallos;
los escenarios omitidos o fallidos siguen bloqueando la integración.
