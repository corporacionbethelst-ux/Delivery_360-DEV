# Pruebas de la entrega 205

Usar una zona descartable del laboratorio y una cuenta Gerente o Superadmin.
No experimentar con solicitudes ni zonas operativas.

1. Ante una eliminación incierta, conservar su clave y pulsar Conservar copia
   en este navegador. Confirmar Conservar copia local. No debe repetirse el POST.
2. Cerrar esa pestaña. Abrir el catálogo con la misma cuenta en el mismo perfil
   del navegador. No debe consultarse ni importarse nada automáticamente.
3. Abrir Recuperar copia de este navegador y pulsar Leer copia local. Comprobar
   zona y clave. Recuperar en esta pestaña restaura la solicitud pendiente sin
   GET ni POST. Un diario de pestaña ya ocupado no se reemplaza.
4. Consultar el comprobante explícitamente: un resultado completo confirma;
   404, error o contradicción mantienen la incertidumbre y no repiten el envío.
5. Para retirar la copia local, volver al catálogo y leerla. Verificar comprobante
   de la copia debe habilitar Retirar copia local verificada solo si coincide
   la identidad completa. Retirarla no borra el comprobante ni el diario de la
   pestaña. Una copia cambiada entre verificación y retirada se conserva.
6. Con fixtures sintéticos, intentar guardar desde dos pestañas a la vez: solo
   una reserva debe ganar. Probar cuenta ajena, copia alterada, almacenamiento
   inaccesible, cambio de sesión y cierre durante una lectura. Conservar datos
   anteriores y retirar únicamente respuestas privadas tardías.

Los contratos nuevos se ejecutan con Jest. El recorrido de Chromium usa IndexedDB
nativo a 320 y 390 px, cierre real de pestaña e intentos desde dos pestañas.
Intercepta la API: las escrituras HTTP que registra son simuladas. El laboratorio
nativo existente, recuperación poblada, seguridad e inventarios siguen separados.

Conservar también el archivo externo: el navegador puede eliminar sus datos.
