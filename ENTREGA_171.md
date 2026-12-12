# Entrega 171 — memoria acotada para límites locales de solicitudes

Las ventanas fija y deslizante del fallback local conservaban identificadores
abandonados. Ahora un almacén por proceso acota presupuestos, eventos e identidad:
4.096 presupuestos, 65.536 timestamps y 512 caracteres por identificador por
defecto, ajustables como argumentos de construcción. No son cifras de capacidad
certificada del negocio ni de sesiones simultáneas.

Un heap mantiene exactamente un temporizador por presupuesto. En la siguiente
consulta se retiran eventos vencidos, incluso de identidades que no vuelven a
consultar; una ventana parcialmente vigente conserva los eventos restantes. Los
rechazos no añaden timestamps ni temporizadores ni prolongan el vencimiento.
Los contadores de ventana fija tampoco crecen con cada rechazo.

Al llenar las cotas se rechaza con el contrato 429 existente, sin expulsar un
presupuesto activo ni conceder intentos sin contabilizar. Los presupuestos
conocidos siguen disponibles dentro de su propio cupo y de la capacidad global.
Retry-After indica cuándo volver a consultar, sin prometer admisión. Estrategias
y políticas distintas no colisionan; un lock protege la admisión local entre
hilos. Un retroceso del reloj conserva el presupuesto hasta que el reloj alcance
su marca anterior; no se recargan cupos por cambiar la hora. Se rechazan políticas
inválidas y relojes no finitos sin corromper el historial.

Se mantienen rutas, presupuestos de autenticación por IP, excepciones CORS/health,
cabeceras y mensajes del middleware. Las ramas Redis y el fallback token_bucket
conservan su comportamiento anterior; no se activan ni se certifican para varios
procesos. Quedan pendientes Redis asíncrono/atómico y admisión de bcrypt, además
de carga/SLO/hardware representativos y aceptación operativa.

49 contratos nuevos cubren saturación, expiración global y parcial, claves,
políticas, reloj, concurrencia y fallback ante fallo Redis, además del 429 real
con CORS. Se conservan los 18 contratos previos de autenticación y los 147 del
control temprano: este pasa a 214 casos. La aceptación exige 4.317 backend con
solo dos omisiones opcionales de SDK, 4.323 frontend, 152 herramientas, seguridad,
imágenes, 28 escenarios y restauración. El PR registra el commit exacto aprobado.

Sin migraciones ni cambios de frontend, moneda o dependencias. La 170 quedó
cerrada con su CI main e imágenes por digest verificados. Sin despliegue.
