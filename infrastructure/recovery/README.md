# Recuperación: preparación y ejercicio

Este paquete prepara la revisión de copias y el ensayo local. No instala una
solución de copias ni habilita comandos contra producción. recovery.py está
limitado al laboratorio marcado; no debe adaptarse cambiando sus identidades
para conectarlo a una base real.

## Alcance de los datos

El paquete actual conserva PostgreSQL en formato custom, tablas/fingerprints,
head de migración y documentos con bytes, permisos y propietario. Redis se
recrea como caché; no es una fuente de verdad respaldada. Las credenciales del
laboratorio, sesiones activas, imágenes, DNS, certificados y secretos no forman
parte de ese paquete de datos. El destino se inicia con secreto nuevo y con
proveedores/jobs externos deshabilitados. No se ejecutan seeds ni migraciones.

El backup es offline: la aplicación se pausa por acción explícita del operador;
se exige identidad de origen, ausencia de conexiones ajenas y comparación de
DB/documentos antes y después. No representa copia online ni PITR/WAL continuo.
Un hash detecta cambios, pero no autentica por sí solo al productor del respaldo.

## Objetivos que decide negocio

RPO limita la pérdida aceptable de datos respecto al incidente; RTO limita el
tiempo total hasta recuperar servicio validado. Ambos requieren valores y
responsables explícitos. No se deducen del tiempo de CI, la frecuencia deseada
de copias ni la fecha mtime de un archivo.

Los respaldos nuevos incorporan capture_window: comienzo y fin UTC más duración
monotónica. recovery_point.py muestra una cota conservadora de antigüedad desde
el comienzo, ligada al digest del manifiesto. No confirma la última transacción
ni la continuidad del calendario. En backups antiguos sin ventana indica
antigüedad desconocida. Una copia reciente no demuestra que exista otra fuera
del equipo ni que pueda recuperarse sin las credenciales del equipo perdido.

El ensayo de restauración mide preflight, restauración/verificación y cierre.
No incluye creación del backup, detección del incidente, decisión humana ni
provisión del destino. Su referencia previa de 600 segundos es técnica, no un
RTO de producción. Los resultados negativos se conservan.

## Ejercicio en infraestructura definitiva

Cuando exista servidor, acordar alcance, RPO/RTO y responsables antes del ensayo.
Identificar revisión de imágenes, conjunto de datos y referencia temporal del
incidente; conservar esa evidencia fuera del origen. Revisar también ubicación
independiente de las copias, acceso autorizado, retención y recuperación de las
credenciales mediante el proveedor que se elija. La retención no se ejecuta aquí:
ningún respaldo, imagen o volumen se elimina automáticamente.

Reservar un destino aislado nuevo, con espacio y dependencias verificadas. El
origen se conserva. Registrar los tiempos de detección/decisión/provisión además
de restauración y validación; no mezclar reloj UTC con duración monotónica sin
comprobar coherencia. Documentar el punto recuperado con evidencia de datos,
no solo edad del archivo. Validar DB, migración, documentos, acceso por roles,
órdenes, importes USD/VES y comprobantes; las lecturas no deben modificar historia.

Confirmar efectos externos desactivados en la copia y recepción de alertas del
ejercicio por el canal autorizado. Conservar fallos y compararlos con objetivos;
no borrar intentos para convertir un resultado fallido en una aprobación.
El responsable de infraestructura y negocio revisa resultados y límites antes
de aceptar recovery.production-drill. Este documento no marca ese criterio como
cerrado ni modifica el catálogo de preparación productiva.

## Evidencia y privacidad

Los archivos de DB/documentos y manifiestos son privados. Los informes contienen
hashes, conteos y tiempos; no publicar payloads, tokens ni credenciales. CI usa
solo datos sintéticos y conserva informes de fallos/antigüedad junto con su ensayo
real, fuente e imágenes. Cotejar IDs/digests de Actions con los logs de subida;
no confundir esa comprobación con descargar y calcular el hash del ZIP.

Ver RECUPERACION_LOCAL.md para comandos del laboratorio. Cloud sigue sin arrancar;
la copia local, sus respaldos y sus volúmenes permanecen sin modificaciones.
