# Entrega 190 — evidencias e historial para preparar una reversión

Se verificó primero la publicación de la entrega 189: main `2e25d5a7f31ba115bd20ff93b38a08027b691acb`, CI 50300077714 con 17 jobs aprobados, ambos digests, inventarios publicados AMD64/ARM64 de 73 paquetes y exportaciones de caché completadas.

Dos módulos aditivos cotejan metadatos guardados de publicación y el historial
Git local antes de generar una revisión de reversión. Exigen run, SHA, artefacto,
digest, jobs completos y últimos intentos aprobados. No aceptan un éxito anterior
si el último intento falló ni una página parcial que oculte comprobaciones.

El ZIP se verifica por SHA256 y contiene un único manifiesto limitado. Los
archivos JSON son acotados y rechazan claves duplicadas. La salida omite campos
privados y los errores no reflejan rutas ni excepciones. Git solo consulta
objetos locales; se verifican commits distintos y ascendencia, sin checkout,
fetch ni cambios de configuración. Se rechazan repositorios promisor.

La revisión conserva todos los controles y contratos de la 189. Sus evidencias
consistentes no autentican documentos ni certifican registro vivo, caché o
compatibilidad de datos; las banderas correspondientes permanecen falsas.
El generador no despliega, migra, restaura ni revierte datos.

36 contratos nuevos incluyen Git temporal real y casos negativos de publicación,
intentos, ZIP, historial, privacidad, límites y archivos existentes. CI produce
dos revisiones sintéticas con trece JSON y dos ZIP, conserva el historial de sus
commits y valida diez recursos Kubernetes 1.34. Continúan 4.718 pruebas backend
más dos omisiones previstas de SDK, 591 controles tempranos, 4.384 frontend en
192 suites, 391 herramientas y los 28 escenarios funcionales con recuperación
y ensayos de 50 cuentas.

Backend, frontend, infraestructura, dependencias, pruebas y comandos anteriores
permanecen intactos. Siguen infraestructura, autenticidad de evidencias,
compatibilidad, SLO, RPO/RTO y aceptación real; global 22/35 y rendimiento 2/4.
Procedimiento en EVIDENCIAS_PUBLICACION.md y REVERSIÓN_OFFLINE.md.
