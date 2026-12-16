# Entrega 182 — GPS y lecturas propias de cincuenta repartidores

La entrega 181 se cerró antes de desarrollar: main `f 5 fa 664`, CI 49702900277
aprobado, imágenes por digest e inventarios publicados AMD64/ARM64 de 73 paquetes
coincidentes con el lock auditado y ambas exportaciones GHA completadas.

## Ensayo mixto de laboratorio

El ensayo anterior de lecturas permanece. El nuevo `scripts/local_rider_mixed.py`
usa 50 usuarios persistidos y JWT distintos, cada uno con su repartidor y una orden
propia no vacía. Verifica identidad HTTP y 50 rechazos 403 de órdenes ajenas antes de
medir. Cada cliente envía un heartbeat, consulta su perfil y consulta sus órdenes,
en ese orden, sin escrituras simultáneas del mismo repartidor. El perfil debe
conservar propietario, coordenadas enviadas y fecha UTC confirmada por el ACK;
las confirmaciones sucesivas deben avanzar en el tiempo.

Por defecto ejecuta 9 rondas durante al menos 120 s, con 15 s entre inicios reales:
450 escrituras GPS y 900 lecturas,1.350 operaciones medidas. No recupera retrasos ni
reintenta solicitudes.429, propietario incorrecto, ACK inválido, lectura GPS
incoherente, p95 fuera del objetivo o ronda demasiado lenta hacen fallar el ensayo.
Una escritura o lectura fallida impide las siguientes llamadas de ese cliente en
la ronda. Espera a que terminen los trabajadores antes de limpiar. Las muestras
solo incluyen endpoint, índice de cuenta, estado, latencia y error clasificado;
no guardan tokens, coordenadas, identidades o filas de negocio.

## Documentación física y limpieza

`rider_mixed_documents.py` agrega 200 documentos APROBADO con archivos físicos
sintéticos a las 50 cuentas exclusivas del ensayo. Comprueba elegibilidad mediante
el servicio real: no desactiva la revisión de documentos ni excepciona permisos.
Cada directorio necesita un marcador del run/instancia y nombres/bytes conocidos.
No adopta carpetas existentes ni sigue symlinks. Valida toda la cohorte antes de
borrar archivos; rechaza contenido desconocido o alterado y nunca usa rmtree.

Elimina primero documentos verificados y luego sus 50 usuarios,50 repartidores y
50 órdenes. Si la limpieza de documentos falla, no ejecuta la cascada de perfiles.
Tolera limpieza parcial y repetida de elementos propios; perder la salida del
seed no elimina el contexto necesario para recuperar sus IDs. Un directorio sin
marcador se conserva como desconocido y el ensayo falla, incluso si fue creado
justo antes de una interrupción. No presume propiedad para ocultar una limpieza
incompleta. Compara 28 tablas originales y el manifiesto completo del volumen de
uploads antes/después, incluidos hashes de los documentos originales.

## Verificación requerida antes de integrar

26 contratos nuevos de herramientas elevan esa suite a 220. Tres casos nuevos del
backend verifican importación desde proceso limpio y PostgreSQL/PostGIS con 200
documentos físicos, elegibilidad real, heartbeat/lectura HTTP con JWT y rechazo
de archivos desconocidos antes de borrar filas. Los cinco casos nuevos/anteriores
de los workers pasaron localmente con PostGIS real; los originales permanecen.
El conjunto backend requerido es 4.616 aprobados y dos omisiones previstas de SDK
opcionales; frontend permanece 4.384/192 suites, sin cambios en sus archivos.

El CI agrega un paso independiente después del ciclo real de órdenes, cuando el
volumen de documentos ya existe. Tiene 6 minutos y objetivo técnico local p95≤2.000 ms
por endpoint/ronda. Mantiene el presupuesto de 56 minutos, los 28 escenarios anteriores,
las 400 lecturas de 50 cuentas,1.300 lecturas prolongadas, cobertura, seguridad, revisión
visual e inventarios. Un fallo de medición, datos originales o limpieza impide
aprobar. No se despliega aplicación ni se arrancan los contenedores originales.

## Alcance y pendientes

No cambia código de aplicación, permisos, dinero, frontend, dependencias o esquema.
La fixture emite JWT para medir sesiones existentes; no mide login, WebSocket,
latencia de teléfonos ni servicios externos. El pico observado se refiere a ciclos
de repartidor, no supone 50 llamadas HTTP simultáneas. Las tasas incluyen las pausas
de toda la fase medida; el timeout HTTP5 s es por fase del transporte, sin prometer
cancelación de una operación ya admitida por el servidor.

Este ensayo prepara R3; no certifica un SLO empresarial ni capacidad productiva.
Siguen SLO acordados, infraestructura definitiva, carga representativa y aceptación.
Rendimiento 2/4 (50%) y global 22/35(~63%) se mantienen. Ver OBJETIVOS_CAPACIDAD.md.
