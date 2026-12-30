# Publicación y despliegue verificable

Esta configuración prepara un despliegue; no acredita que exista un entorno
productivo. No crea credenciales, base de datos, TLS, almacenamiento ni ingress.
Tampoco ejecuta migraciones, pagos, mensajes o facturas.

## Qué cambia

El frontend usa Node 24 y Next 15.5.29 en modo standalone, con servidor de
producción y usuario no root. La API pública se compila como `/api/v1`; el ingress
encamina `/api` al backend y el resto al frontend. El mismo digest puede pasar por
staging y producción sin reconstruir URLs. Los Dockerfile conservan validación
TLS; una CA de proxy puede entregarse opcionalmente como secreto BuildKit
`proxy_ca`, nunca como archivo incluido en la imagen.

El backend usa UID 10001, sin reload ni migraciones automáticas. Su readiness
consulta PostgreSQL y Redis con plazo de dos segundos y devuelve **503** si falla
cualquiera. Liveness no consulta dependencias. Los probes incluyen el Host público
para respetar TrustedHostMiddleware. La política actual exige un subdominio de
`delivery360.com` en producción; usar otro dominio requiere cambiar y validar esa
política, no desactivar la comprobación.

Los dos Deployments tienen raíz de solo lectura, capacidades retiradas,
seccomp RuntimeDefault, recursos limitados y sin token de ServiceAccount.
Los uploads usan un PVC persistente; solamente caché y temporales son efímeros.
Son cinco recursos: dos Deployments, dos Services y un Ingress NGINX con TLS.

## Publicación de imágenes

`CI/CD Pipeline` ejecuta backend, frontend con el umbral de cobertura existente,
auditoría npm de producción, contrato de release, construcción/pruebas de
navegador de la imagen frontend y Trivy con fallo en HIGH/CRITICAL. El job
`release-readiness` exige que todos terminen correctamente. Las imágenes solamente
se publican en eventos push después de ese gate; los PR construyen y prueban el
frontend sin publicar imágenes.

Los tags son `ghcr.io/<repositorio-en-minúsculas>/<componente>:sha-<SHA completo>`.
El artefacto `release-images` registra **ambos digests publicados**, el repositorio,
el SHA completo y `/api/v1`. Los planes consumen referencias `@sha256`, no tags
mutables. Sus ejemplos de CI usan digests sintéticos y no son releases aplicables.
Una auditoría npm limpia no sustituye el escaneo de la imagen final ni el del
backend. La publicación multiarch y los paquetes Python siguen requiriendo su
validación efectiva en CI.

## Preparación del entorno

Un administrador debe preparar y verificar, antes de cualquier apply:

- Namespace `delivery360-staging` o `delivery360` y un contexto Kubernetes
  inequívoco. Configurar `KUBE_CONTEXT` en las variables del environment de GitHub.
- Secret del environment `KUBECONFIG`, codificado en base64, con permisos mínimos
  para esos recursos y namespace. Nunca incluirlo en el repositorio o los logs.
- Secret `delivery360-runtime` con `DATABASE_URL`, `REDIS_URL` y `SECRET_KEY` reales;
  agregar por canal seguro las demás opciones de proveedores necesarias.
  Desde la entrega 73, el backend rechaza en producción el secreto predeterminado,
  espacios extremos o longitud insuficiente: 32/48/64 caracteres para HS256/384/512.
  JWT_ALGORITHM debe ser uno de esos algoritmos y las duraciones, positivas.
- Secret TLS `delivery360-tls`, DNS y controlador ingressClass `nginx` funcionales.
- PVC `delivery360-uploads` en estado Bound y escribible por UID/grupo 10001.
  Producción exige `ReadWriteMany` para las dos réplicas; staging usa una réplica,
  pero su rolling update también puede necesitar almacenamiento compartido o
  ajustar la estrategia al proveedor antes de operar.
- Acceso de los nodos a las imágenes GHCR. Si son privadas, configurar pull
  credentials en el namespace/ServiceAccount; estos manifiestos no crean tokens.
- Backups de DB/uploads, restauración ensayada, esquema compatible con ambas
  versiones durante el rolling update y procedimiento de migración/rollback.
- Protección real de los environments con revisores y restricciones de ramas,
  y protección de main descrita en [rulesets](../../.github/rulesets/README.md).

Los chequeos de preflight verifican configuración de runtime, volumen,
contexto y el certificado TLS para el mismo hostname del plan. Desde la entrega
305, TLS requiere un Secret `kubernetes.io/tls` con base64 y PEM válidos, clave
privada correspondiente y una cadena de servidor confiable para ese dominio.
La cadena debe estar vigente ahora y conservar al menos **24 horas** de vigencia.
Se comprueban ambos momentos; incluir una CA en el Secret no la vuelve confiable.

El runner necesita Python con SSL y el ejecutable `openssl` (disponible en el
runner Ubuntu del workflow). Se usa el almacén de confianza del sistema; una CA
privada administrada requiere configurar su confianza por el canal del operador
(por ejemplo, `SSL_CERT_FILE`). No se descarga una CA desde el Secret ni se
desactiva la validación. Las claves deben estar sin cifrar, como necesita ingress.
Cada campo PEM tiene un límite de 128 KiB. Los archivos temporales usan directorio
0700 y archivos 0600, se retiran incluso al fallar y no se imprimen. Los comandos
de verificación tienen un plazo de 10 segundos y salida descartada.

La comprobación es de solo lectura. Un certificado inválido, una clave diferente,
un dominio ajeno, una cadena incompleta, la falta de OpenSSL o un timeout detienen
el preflight antes del dry-run y de aplicar recursos. El CLI exige `--host`; el
workflow transmite el mismo `PUBLIC_HOST` utilizado para renderizar el plan.
Se conservan la confirmación exacta del namespace, el contexto esperado y la
declaración separada de migraciones/backup.

Desde la entrega 306, los campos inspeccionados del Secret de runtime deben tener
base64 válido, texto UTF-8 no vacío, sin controles ni espacios en los extremos y
un máximo de 16 KiB decodificados por valor. Se valida lo siguiente sin imprimir
valores ni abrir conexiones:

- `DATABASE_URL`: `postgresql://` (normalizado por la API) o
  `postgresql+asyncpg://`, con host, base de datos y puerto válido si se indica.
- `REDIS_URL`: `redis://` o `rediss://`, con host, puerto válido y base numérica
  no negativa cuando se especifica. Se admite ACL, IPv6 y credenciales escapadas.
- `DATABASE_URL_SYNC`, si se incluye: `postgresql://` o
  `postgresql+psycopg2://`. Omitir la clave si no se usa; un valor vacío es inválido.
- `SECRET_KEY`, `JWT_ALGORITHM`, `ALGORITHM` y duraciones JWT, cuando correspondan:
  la misma política de autenticación de producción de la API, ahora compartida en
  un módulo puro. Ambos despliegues, staging y producción, requieren clave distinta
  del ejemplo y al menos 32/48/64 caracteres para HS256/HS384/HS512, sin espacios
  extremos. Las duraciones deben ser enteros positivos. Se conservan los valores
  predeterminados de la API: HS256, 30 minutos de acceso y 7 días de renovación.

Los esquemas de las URLs deben estar escritos en minúsculas. Los demás parámetros
del driver y la existencia, permisos, contraseñas, TLS y alcance de esos servicios
requieren comprobación administrativa independiente. Los campos adicionales de
proveedores no se validan ni se transforman en este paso. La configuración local
de desarrollo conserva su política anterior. El CLI no carga `.env` ni inicializa
la aplicación para inspeccionar el Secret.

Los errores del runtime muestran únicamente códigos fijos:

| Código | Revisar por canal seguro |
|---|---|
| `RUNTIME_SECRET` | Estructura del objeto y su campo `data` |
| `RUNTIME_DATABASE_URL` | Codificación y formato de la URL de PostgreSQL |
| `RUNTIME_DATABASE_URL_SYNC` | URL síncrona opcional |
| `RUNTIME_REDIS_URL` | Codificación y formato de la URL de Redis |
| `RUNTIME_AUTH` | Clave, algoritmos admitidos y duraciones JWT |

No copiar credenciales en issues o logs para resolver esos errores. Un runtime
inválido detiene el flujo antes de solicitar TLS/PVC o aplicar recursos. El
preflight no comprueba conectividad de proveedores, permisos de escritura,
recuperación de backups o compatibilidad de migraciones.
La comprobación TLS local tampoco comprueba DNS, el certificado servido por el
ingress, revocación/OCSP ni renovación futura. Esas verificaciones corresponden al
entorno definitivo; el workflow mantiene su comprobación HTTPS después del
rollout. No se ha desplegado ni certificado una instalación productiva.

## Plan manual

Usar `Manual verified deployment`, proporcionando environment, SHA completo y
hostname. Mantener **`apply: false`**, su valor predeterminado, para generar solo
el artefacto `reviewed-release-plan`. No se contacta el clúster en esta modalidad.

El plan exige la corrida push más reciente del mismo SHA y repositorio en
`.github/workflows/ci-cd.yml`: completada con éxito, en main para producción o
main/develop para staging. Un éxito anterior no oculta un reintento fallido.
Descarga sus digests, valida su identidad y comprueba el schema Kubernetes 1.34.
Revisar imágenes, namespaces, host, recursos y almacenamiento del JSON resultante.

Un apply es una operación separada y explícita: `apply: true`, `migrations_ready:
true` y la confirmación exacta `APPLY delivery360-staging` o `APPLY delivery360`.
`migrations_ready` es una declaración del operador de que preparó backup, esquema
y rollback; **no ejecuta ni demuestra migraciones**. El workflow verifica contexto
y prerrequisitos, hace dry-run contra el servidor, aplica el plan y espera ambos
rollouts. Comprueba login público y rechazo 401 de la API sin autenticación.
Una falla posterior al apply no hace rollback automáticamente: inspeccionar el
estado y aplicar el procedimiento revisado. Nunca retroceder un esquema destructivo
solo mediante `kubectl rollout undo`.

El preflight y dry-run no son transaccionales. Las protecciones de GitHub solo
están activas si un administrador las configura en el servicio.

La entrega 73 agrega auditoría del runtime Python instalado y smoke del contenedor
backend como requisitos del gate. Los cuerpos HTTP y tiempos de recepción tienen
límites explícitos; comprobarlos con tráfico y conectividad reales antes de apply.
Contrato: [SECURITY_AND_REQUEST_LIMITS.md](../../backend/SECURITY_AND_REQUEST_LIMITS.md).

## Validación local sin clúster

Desde la raíz, con Python 3.11, OpenSSL disponible y dependencias de
`scripts/requirements-release.txt` en un entorno virtual:

```bash
python -m unittest discover -s scripts/tests -v
python scripts/release.py --help
python scripts/validate_manifest.py staging-plan.json production-plan.json
```

Los planes deben generarse previamente con `release.py manifest` y `render`; sus
argumentos exigen SHA completo y dos digests. Usar valores sintéticos únicamente
para pruebas offline. El JSON de `manifests/workloads.json` es una plantilla y
debe renderizarse antes de validar o aplicar.

## Fase 3: integridad del plan y verificación del destino

El workflow manual ahora conserva un paquete reviewed-release-plan con el plan,
release-images.json y deployment-review.json. La revisión offline compara todos
los recursos con el render esperado y registra el SHA-256 de los bytes exactos.
Apply recibe ese hash desde el job plan y vuelve a verificar el paquete antes
de cargar kubeconfig. Cambiar solo el informe no permite cambiar el plan aprobado.

Todas las operaciones kubectl de despliegue fijan --context y el namespace
cuando corresponde. Se mantienen confirmación, migraciones preparadas, preflight
TLS/runtime y dry-run antes del apply. El kubeconfig usa archivo único 0600,
límite de 1 MiB y limpieza limitada a la ruta creada. Su secreto solo se entrega
al paso que lo carga.

Los recursos y pods incluyen delivery360.com/revision. Después de rollout status
se comparan revisión, ambos digests, generaciones, réplicas y ajustes controlados.
La prueba pública exige exactamente login 200 HTML y auth/me 401 JSON usando TLS
validado, sin redirecciones ni cookies. Sus informes nunca conceden aceptación
productiva. No se publica el objeto Kubernetes completo ni el kubeconfig.

Consultar [fase 3](../../FASE_3_INFRAESTRUCTURA.md) para alcance, límites y
procedimiento. El usuario no tiene todavía servidor/dominio; no hay staging
desplegado por este bloque. Los ejemplos de CI son sintéticos.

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
