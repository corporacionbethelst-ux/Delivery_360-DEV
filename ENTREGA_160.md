# Entrega 160 — Reutilización de dependencias al publicar imágenes

La publicación de imágenes multiarquitectura vuelve a instalar dependencias
en cada entrega. Se agrega una caché de BuildKit en GitHub Actions con APIv2,
separada para backend y frontend. El modo máximo permite reutilizar etapas
intermedias de dependencias, además de las capas finales.

Ambas construcciones solicitan las imágenes base actualizadas. El backend
excluye siempre la etapa `production` de la reutilización: su instalación de
paquetes del sistema, copia del runtime y permisos se vuelven a ejecutar.
Se mantienen los hashes de dependencias Python, pip check y npm ci con lock.

La importación sin caché disponible conserva la construcción normal. Un fallo
al exportar la caché no invalida una imagen ya construida; esta tolerancia se
limita a la exportación de caché, sin continue-on-error en jobs o pasos. Los
errores de construcción, publicación, pruebas e inventarios siguen bloqueando.
No se añaden credenciales al contexto de construcción; se conservan exclusiones
de archivos de entorno y datos en los Docker contextos existentes.

Los jobs siguen esperando release-readiness, se publican en los eventos push
admitidos y conservan permisos, plataformas AMD64/ARM64, tags por commit y
digests. La comprobación posterior de inventarios publicados no cambia. Las
pruebas, auditorías de seguridad y el laboratorio no usan esta caché nueva.
GitHub aplica su propia visibilidad por rama y límites de almacenamiento.

El primer push debe poblar las cachés; su beneficio requiere ejecuciones
posteriores con entradas reutilizables y almacenamiento disponible. No se
afirma un ahorro medido ni capacidad de producción. No modifica Dockerfiles,
dependencias, aplicación, frontend, reglas monetarias, OTP o datos; no despliega.
