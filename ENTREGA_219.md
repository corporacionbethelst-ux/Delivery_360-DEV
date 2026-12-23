# Entrega 219: exportación privada de actividad diaria

Descarga CSV explícita de las filas diarias consultadas, con inicio, fin exclusivo,
zona horaria y fecha de consulta originales. Distingue pedidos por creación y
entregas por finalización; no mezcla cohortes ni añade ingresos. Omite destinos,
clientes, posiciones GPS, cuentas y colas. Conserva ceros y números enteros seguros.

Sin peticiones HTTP adicionales. El callback verifica cuenta, rol, credenciales,
revisión de sesión, período y snapshot vigentes antes y después de preparar filas.
Durante carga o error se bloquea la descarga; errores privados en modal central e
información de archivo preparado abajo a la derecha. Usa el serializador CSV
existente y su protección de celdas. Backend, importes y permisos sin cambios.
Avance22/35 (63%): exportar no equivale a aceptación ni conciliación financiera.
