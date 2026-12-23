# Entrega 213: retomar una ronda de aceptación guardada

El centro permite seleccionar un informe v1 exportado anteriormente, revisarlo en
un modal y retomar explícitamente sus resultados y observaciones. Deben coincidir
cuenta, rol, revisión Git, dispositivo y navegador con los datos introducidos
independientemente en el formulario. El inicio original se conserva: no se
atribuyen resultados antiguos a otra ronda o a otro equipo.

El lector limita el archivo a 64 KiB y cinco segundos. Verifica UTF-8, estructura,
claves JSON duplicadas incluso escapadas, profundidad, identificadores, estados,
observaciones, fechas UTC, contadores y línea base. Rechaza aprobaciones forjadas
y resultados incoherentes. Los errores muestran un mensaje acotado en modal central.

La lectura y la aplicación se ligan a la cuenta y generación originales. Cambiar
cuenta, rol o credenciales, desmontar la página o sustituir la lectura retira las
respuestas tardías. Cancelar conserva los campos; no aplica el archivo. La ronda
activa no se reemplaza mediante importación y sus metadatos quedan bloqueados.

El archivo continúa siendo una declaración no autenticada. No prueba qué binario
se ejecutó ni acredita aceptación humana. No hay persistencia automática, envío
al servidor, escrituras de negocio ni cambios de porcentaje. Se debe conservar
el archivo original y descargar los avances antes de cerrar la sesión.

Esta entrega y la 214 se publican como dos commits dentro de una integración
con CI completo del resultado conjunto. La publicación212 se verificó antes de
aplicar cambios: 17 trabajos, dos ZIP, digests, cachés e inventarios AMD64/ARM64.
