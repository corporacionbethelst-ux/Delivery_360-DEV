# Entrega 209: copias operativas de creación de órdenes

La confirmación y la consulta independiente comparten descarga explícita del
comprobante original completo validado. El JSON usa formato y nombre propios,
conserva identidad, clave, fecha original con microsegundos y precios USD como
texto decimal. No incorpora datos de cliente, credenciales ni el precio actual.

Cada descarga vuelve a comprobar cuenta, rol, credenciales e identidad de orden
y solicitud. Reutiliza el validador existente y rechaza importes, versiones,
fechas, campos extra o vínculos contradictorios antes de crear un archivo.
Un cambio de credenciales retira controles y errores de la sesión anterior.
Abrir la pantalla o confirmar una creación no descarga automáticamente.

La copia se prepara localmente, sin HTTP adicional, reenvíos, cambios de precio
ni modificación del recordatorio. No es una firma digital, confirmación de pago,
copia de seguridad ni archivo que autorice otra creación. Se debe conservar de
forma privada y verificar su clave en línea con la cuenta original. No se añade
importación ni se confía en archivos modificados por terceros.

El error de descarga aparece en modal central con mensaje acotado; el resultado
informativo usa la notificación inferior derecha existente. El formulario
conserva su estructura y colores. La confirmación deja espacio de desplazamiento
bajo las acciones y sitúa la descarga antes de la clave para evitar que un aviso
inferior tape el botón en móvil. La consulta conserva acciones fuera del cuerpo
desplazable y muestra primero importe original y alcance.

El navegador de producción agrega 24 casos en 320/390 píxeles: tres roles en
ambas vistas, creación nueva, recordatorios actuales/antiguos, denegación por
ausencia, respuestas contradictorias y fallo/reintento de descarga. Comprueba
20 archivos JSON exactos; las dos creaciones son simuladas explícitamente.
Se conservan los 452 casos anteriores. El laboratorio agrega un escenario de
lectura con API real: cuatro descargas desde ambas vistas, denegación a otra
cuenta y hashes de 28 tablas protegidas idénticos. El precio original USD 0,50
se conserva cuando el precio actual de la orden es USD 0,70.

Backend, API, servicios, dependencias, OTP y protocolos de creación permanecen
intactos. La integración exige verificar primero CI y publicación de main208
5aa607051ec1d6c7c1f02a412505ad7ff7599593, ejecución 50955338768, y aprobar el CI
completo de la fuente 209. La preparación aislada no declara cerrada una publicación.
