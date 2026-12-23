# Dependencias del laboratorio de CI

`python scripts/ci_test_dependencies.py --output ci-test-dependency-pulls.json`
prepara exclusivamente `postgis/postgis:16-3.4` y `redis:7-alpine`.
No acepta imágenes arbitrarias ni modifica la configuración de autenticación o TLS.

Cada descarga tiene como máximo tres intentos de 45 segundos. Solo se repite
cuando aparece una condición transitoria reconocida o vence el plazo. Entre
intentos se esperan uno y dos segundos. Autenticación, permisos, certificados,
referencias inválidas y errores desconocidos detienen el proceso. La inspección
del digest se ejecuta una sola vez y su fallo también detiene la preparación.
El paso de CI tiene un límite externo de siete minutos.

El informe contiene las dos referencias, los digests observados y los intentos.
Es una observación del daemon después del pull, no una garantía de futuras
resoluciones del tag ni una firma del proveedor. No se añade un registro alternativo,
una descarga sin TLS ni un fallback que ignore el error.

El arranque posterior usa `docker run --pull=never`. Si falta la imagen, falla.
Se mantienen la espera de disponibilidad de PostgreSQL/Redis, los permisos de
contenedores y todas las pruebas de API, cuotas, cierre y SDK. No se repiten
operaciones de negocio ni el arranque de contenedores cuando el resultado es incierto.

Los artefactos `test-dependency-pulls-false` y `test-dependency-pulls-true` conservan
el informe de cada perfil. Si la preparación falla no se emite un informe de éxito.
Una descarga puede haber dejado capas en la caché antes del fallo; ello no convierte
el trabajo en aprobado ni autoriza saltarse las pruebas.

Para un fallo de infraestructura en una publicación anterior, revisar primero el
log y repetir los trabajos fallidos del mismo commit. Conservar todos los intentos
y seleccionar el más reciente de cada trabajo al comprobar el CI completo. No
confundir los trabajos correctos de un intento anterior con la aprobación de un
trabajo más reciente que haya fallado.

## Preparación de navegador (215)

El trabajo frontend-container utiliza scripts/ci_browser_dependencies.py en
GitHubActions: Playwright1.56.0, dependencias del sistema y Chromium. Cada comando
dispone de hasta180s y el conjunto de600s. Solo fallos transitorios reconocidos
tienen un segundo intento; permisos, certificados, locks o errores desconocidos
fallan. Los comandos de pruebas no se repiten. El reporte browser-setup.json
forma parte del artefacto de navegador. No se desactiva verificación TLS.
