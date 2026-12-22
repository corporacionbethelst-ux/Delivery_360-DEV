# Entrega 210: archivos mínimos para consultar creaciones inciertas

Una creación con resultado incierto conserva su clave en la pestaña, pero al
cerrarla solo quedaba copiarla manualmente. La pantalla permite ahora descargar
un archivo mínimo desde un recordatorio v2 vigente. Comprueba que cuenta, clave
y texto original del recordatorio siguen coincidiendo al pulsar. Rechaza
recordatorios cambiados, retirados, antiguos o no verificables sin modificarlos.

El formato `delivery360.order-creation-lookup` conserva únicamente versión,
cuenta y clave UUID. Se diferencia del comprobante completo de la 209 y de los
archivos de zonas. No contiene clientes, contactos, artículos, precios,
credenciales ni un resultado del servidor. La descarga es explícita y local,
sin HTTP, escrituras de negocio ni cambios del recordatorio.

La consulta independiente añade una carga opcional en modal central. Seleccionar
un JSON de hasta 4 KB valida el formato y la cuenta original, muestra la clave
y exige otra acción para aplicarla al campo. Ninguna fase consulta la API,
reserva una creación, importa un borrador ni sustituye recordatorios. El usuario
debe pulsar «Consultar creación» para leer el comprobante del servidor.
Un archivo no demuestra que una orden exista ni autoriza un reenvío.

Se retiran resultados de lecturas tardías tras cerrar, cambiar de archivo,
editar la consulta, desmontar o cambiar cuenta, rol o credenciales. Los controles
permanecen ligados a su sesión de apertura. Los errores son acotados y centrales;
la confirmación informativa conserva el aviso inferior derecho. Se mantiene la
estructura colorida del formulario y las acciones móviles fuera del cuerpo
desplazable. La carga deja de mostrarse al visualizar un comprobante verificado.

El navegador añade 26 casos en 320/390 px y ocho archivos JSON reales, con tres
roles, sesión nueva, recordatorios vigentes/antiguos, archivo ajeno, formatos
incorrectos, límite de tamaño, cancelación y fallos de lectura/descarga. Todos
los recorridos anteriores se conservan. El laboratorio añade un caso que guarda
la clave de una creación ya existente cuyo resultado el cliente desconoce,
cierra el contexto y abre otra sesión sin marcador. Carga la clave y consulta
explícitamente el comprobante original USD 0,50, sin confundirlo con el precio
actual USD 0,70. Otra cuenta no puede aplicar el archivo.

Backend, API, servicios, permisos, dependencias, SDK, OTP y protocolos de creación
permanecen intactos. No se añade replay, importación de órdenes, firma digital,
confirmación de pago ni respaldo automático. La conservación del archivo es
manual y privada. Las tablas protegidas deben conservar sus hashes.

La publicación de main209 `2c6be895ef72c2654b985dd2f7a12b3e3ddd76f7`, ejecución
50970875605, quedó verificada antes de desarrollar esta entrega: 17 trabajos,
ZIP/digests/cachés e inventarios publicados AMD64/ARM64 contra locks.
La integración de la 210 exige aprobar el CI de su revisión final.
