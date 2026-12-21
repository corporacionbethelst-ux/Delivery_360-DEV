# Pruebas de la entrega204

Usar únicamente una zona descartable del laboratorio y su cuenta Gerente o
Superadmin. No experimentar con zonas operativas.

1. En una eliminación con respuesta perdida, comprobar el modal pendiente y
   conservar su clave. Pulsar Guardar archivo de recuperación.
2. Comprobar que la descarga no confirma ni repite la eliminación. El archivo
   contiene solo versión, cuenta, zona, revisión y clave.
3. Cerrar esa pestaña y abrir el catálogo en otra, con la misma cuenta. Pulsar
   Recuperar solicitud desde archivo y seleccionar el JSON conservado.
4. Debe aparecer la solicitud pendiente con su misma identidad, bloqueando nuevos
   envíos. No se ejecuta HTTP de comprobante ni eliminación automáticamente.
5. Pulsar Consultar comprobante. Un resultado completo correcto confirma;404,
   error o identidades contradictorias mantienen la reserva.
6. Probar, solo con archivos sintéticos, otra cuenta, un archivo de más de1KB,
   formato inválido y una pestaña que ya tenga reserva. No se sobrescribe ningún
   registro ni se envía una eliminación. No limpiar una incertidumbre real para
   repetir: investigar primero su comprobante con la cuenta original.

Automatización: suite Jest, tipos, lint y compilación de frontend. La recuperación también debe admitir la escritura equivalente de UUID en
mayúsculas y consultar usando la cuenta de la sesión.

El CI conserva
los358checks anteriores y añade16 casos a320/390px:6descargas reales seguidas del
cierre de pestaña,6POSTsimulados únicos y6GETexplícitos; archivos ajenos,alterados,
excesivos,reservas existentes y almacenamiento rechazado no generan escrituras.
Los resultados y capturas se guardan en production-browser-checks/
zone-deletion-recovery-files. El laboratorio nativo y restauración permanecen.
