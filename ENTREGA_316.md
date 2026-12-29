# Entrega 316: contratos de cancelación, correo OTP y eliminación

Esta entrega refuerza tres comandos del servicio compartido de órdenes. Una
respuesta HTTP satisfactoria deja de bastar para aceptar una cancelación o
una aceptación de correo con datos incompletos. Los endpoints y sus controles
transaccionales del backend se conservan.

## Cambios

- Cancelación: se captura la sesión antes del PATCH y se comprueba después de
  recibirlo. El comprobante debe pertenecer a la orden solicitada, tener estado
  CANCELADO y conservar exactamente el motivo enviado tras recortar los
  espacios exteriores. Se aplican también los controles compartidos de precio
  exacto y coherencia entre orden, entrega y repartidor. Las referencias
  históricas de una entrega CANCELADA coherente se conservan.
- Correo OTP: se liga la aceptación a la sesión que inició el POST. Se exige
  estado accepted, canal EMAIL y un mensaje informativo no vacío, acotado a
  500 unidades UTF-16 y sin controles C0/C1. El texto se devuelve sin espacios
  exteriores. La aceptación del transporte no acredita entrega del correo,
  recepción por el destinatario ni conocimiento del OTP.
- Eliminación heredada: se exige un identificador UUID de la orden antes de
  iniciar DELETE. Se rechazan rutas, segmentos relativos y datos no textuales;
  se construye la ruta codificada y se comprueba la sesión antes y después. Se conserva el
  contrato de retorno vacío; no se añade un comprobante de eliminación.
- Las excepciones de cancelación/eliminación ya no imprimen en consola el
  objeto privado de la API. Los errores HTTP siguen propagándose al llamador
  para su manejo; no se ocultan conflictos ni se convierten en éxitos.
- No se añaden reintentos, peticiones GET de recuperación, cambios de estado
  alternativos ni nuevas llamadas de correo o eliminación.

## Verificación

Las pruebas nuevas comprueban identidad/estado/motivo de cancelación, precios
exactos, entrega histórica coherente, cuerpos mal formados o contradictorios,
el límite y contenido de la aceptación de correo, la ruta de DELETE y el
rechazo de respuestas tardías tras cierre de sesión, sustitución de credenciales
o cambio directo del almacenamiento. Comprueban una sola llamada al cliente API por acción y ausencia
de registro de cargas privadas. Las pruebas previas de motivos Unicode,
conflictos y codificación conservan sus verificaciones y ahora proporcionan
credenciales y comprobante válidos para el contrato reforzado.

La validación se ejecuta en el CI del SHA exacto de la rama. El cierre del PR
registra los resultados efectivos, el árbol probado, el merge normal en main
y el estado separado de la publicación de imágenes. El fallo de arranque de
Cloud impide afirmar verificaciones locales nuevas; el código se prepara y se
revisa mediante la conexión GitHub, preservando el historial de la 315.

## Límites y continuidad

Un error de validación del comprobante no demuestra que el servidor rechazara
o cancelara la operación. La comprobación de sesión no cancela una petición
ya iniciada. Esta entrega no incorpora idempotencia nueva, cola de comandos,
bloqueo entre dispositivos ni recuperación de interfaz tras pérdida de respuesta.
El catálogo mantiene pendiente esa revisión específica de los flujos de
cancelación/asignación. La autorización y la coordinación financiera permanecen
en el backend.

La publicación previa que se debe cerrar antes de abrir esta entrega corresponde
a la 315: main 3dcee70ebf26ab3a4954e720e816055eca48b089, PR #489 y ejecución
52579430872. Su resultado y los digests de publicación se documentan en el PR.
La preparación productiva permanece en 23/35 (66%): las mejoras de contrato no
sustituyen la aceptación humana, la infraestructura definitiva o proveedores.
