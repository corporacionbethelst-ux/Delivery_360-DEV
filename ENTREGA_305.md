# Entrega 305: preflight TLS del despliegue

La 304 está integrada mediante el PR #478 en main
`b331125676bb69c711f4e03fa2cd46bf4a35feff`. El cierre de su publicación se
registra con el pipeline 52166498989 y sus artefactos, antes de integrar la 305.

## Comportamiento

El preflight manual deja de aceptar un Secret TLS solo por tener contenido.
Valida base64 y PEM acotados, correspondencia entre certificado y clave, hostname,
cadena confiable de servidor y vigencia actual con al menos 24 horas restantes.
Usa SSL de Python y OpenSSL del sistema; no implementa primitivas criptográficas.
No convierte certificados del Secret en autoridades de confianza.

El mismo hostname validado al generar el plan llega al preflight mediante un
argumento obligatorio. Se mantiene la política actual de subdominios
`delivery360.com` para producción. El control ocurre antes del dry-run y de apply;
ninguna de estas verificaciones escribe recursos del clúster.

Los archivos temporales son privados y se retiran tanto al aprobar como al
rechazar. Las verificaciones están acotadas por tiempo y los errores no muestran
claves, certificados, contraseñas ni salida de procesos. La falta del ejecutable
también rechaza el despliegue.

## Pruebas y alcance

Las pruebas usan una CA e intermediaria efímeras generadas durante el ensayo,
servidores de prueba y una clave alternativa. Cubren hostname, propósito servidor,
cadena incompleta/no confiable, clave incorrecta, certificados vencidos o futuros,
vigencia insuficiente, formatos/tamaños inválidos, claves cifradas, timeout y
retirada de temporales. Conservan los controles previos de contexto, confirmación,
PVC, publicación por digest y migraciones.

No se cambian backend, frontend, locks, tasas de carga ni presupuestos de CI.
No se ejecuta un despliegue real. DNS, TLS servido por ingress, renovación,
revocación, secretos definitivos, restauración y aceptación humana continúan
pendientes en la infraestructura real.

Preparación productiva: **23/35 (66%)**, **12 criterios pendientes**. El nuevo
control técnico fortalece el procedimiento; no acredita por sí solo el criterio
de seguridad productiva ni el de infraestructura.
