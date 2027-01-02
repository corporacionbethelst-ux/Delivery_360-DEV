# Runtime reproducible de Python

La entrega 302 actualiza únicamente redis-py de 5.0.7 a 6.4.0. Kombu 5.7.0,
ya fijado en ambos perfiles, exige un cliente Redis de al menos 6.1.0 al abrir
su transporte. El control del resolver no detectaba esta condición de un extra
no solicitado; una importación de Celery tampoco la ejecutaba. Se comprueban
ahora el transporte real y el arranque de un consumidor con broker aislado.
Se resolvieron de nuevo ambos perfiles en las dos arquitecturas; las versiones
restantes y los recuentos de paquetes se conservan.

Los archivos `base.txt` y `providers.txt` fijan todas las dependencias runtime
con versiones y hashes SHA-256. Los perfiles contienen respectivamente 73 y
105 paquetes; los paquetes compartidos conservan la misma versión. Mantienen
OpenTelemetry API 1.45.3 compatible con FastAPI 0.162.2.

Se resolvieron los requisitos nuevamente con uv 0.12.23 para Python 3.11 en
Linux x86_64 y aarch64, acotados por los inventarios de la entrega 153 aprobada.
Las dos resoluciones de cada perfil produjeron archivos idénticos. No se copió
un `pip freeze` local como sustituto de la resolución. Los hashes corresponden
a las distribuciones admitidas por el índice; no son hashes del código instalado.

Instalación de runtime en un entorno limpio Linux/Python 3.11:

```sh
python backend/runtime_lock.py
python -m pip install --require-hashes -r backend/locks/base.txt
python -m pip check
python backend/runtime_lock.py --installed --profile base
```

Para proveedores opcionales, sustituye `base` por `providers`. El SDK instalado
no habilita servicios ni verifica entregas reales. Docker selecciona el perfil
mediante `NOTIFICATION_PROVIDERS`, instala desde el lock y verifica el inventario
antes de construir la imagen final. El verificador permite únicamente pip,
setuptools y wheel como herramientas de bootstrap adicionales y las registra
por separado; no declara sus versiones como bloqueadas.

Los archivos `.constraints.txt` se derivan de los locks y mantienen las mismas
versiones runtime al instalar herramientas de desarrollo. Las dependencias
exclusivas de desarrollo no están bloqueadas por estos archivos. Los requisitos
principales siguen siendo las entradas legibles del resolver; para runtime
reproducible debe utilizarse el lock, no instalar sólo esas entradas.

`manifest.json` registra el hash de las entradas, locks y constraints, las
versiones y plataformas. El hash de estos textos usa UTF-8 y saltos LF, para
admitir checkouts Windows con CRLF. Esto no convierte los locks Linux en un
runtime nativo Windows; Docker Linux sigue siendo el entorno soportado aquí.

Para actualizar:

1. Revisar requisitos y compatibilidad, incluidos los extras de proveedores.
2. Resolver ambos perfiles con `uv pip compile --generate-hashes --python-version
   3.11 --python-platform ... --no-header --no-annotate`, en ambas arquitecturas.
   Para reproducir las versiones actuales se pueden usar los constraints del
   perfil; para actualizarlas, revisar las restricciones deliberadamente.
3. Comparar ambas resoluciones. Derivar constraints e inventario del resultado,
   actualizar sus hashes y los de las entradas en el manifiesto. No introducir
   URLs de índices con credenciales en archivos generados.
4. Instalar en entornos vacíos con `--require-hashes`, ejecutar `pip check` y
   comparar inventarios. Correr pruebas de herramientas, preflight ASGI,
   PostgreSQL, contenedores y laboratorio real antes de integrar.

La publicación del backend selecciona explícitamente NOTIFICATION_PROVIDERS=true
para disponer de Twilio desde el inicio. El Dockerfile mantiene ambos perfiles
como opciones de construcción; la extensión local
infrastructure/providers/compose.providers.example.yml selecciona providers.
Los locks y versiones revisados son los mismos usados por ambas arquitecturas.

CI compara los inventarios de las imágenes reales con este mismo manifiesto.
ARM64 añade ejecución de la petición ASGI, importación de API/extensiones y
contratos offline de SDKs bajo emulación. No equivale a la batería completa de
negocio y PostgreSQL ejecutada nativamente en ARM64 ni a medir su capacidad.

Después de publicar, el workflow lee la imagen backend por digest en ambas
arquitecturas y vuelve a verificar sus paquetes, sin iniciar su API ni montar
datos. Esto vincula el runtime publicado con el inventario auditado.
También ejecuta y revisa el contrato offline de Twilio/Meta sobre ese digest,
sin red, en ambas arquitecturas. La salida registra los casos comprobados y
external_delivery_verified=false; no acredita configuración o recepción real.

El alcance son versiones y distribuciones Python de aplicación. La imagen base,
paquetes APT y herramientas de construcción no quedan bloqueados completamente;
no se afirma una construcción hermética ni imágenes idénticas bit a bit.
