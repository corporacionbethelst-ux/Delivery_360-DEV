# Verificación de la entrega 211

Los contratos nuevos cubren almacenamiento acotado, guardas de sesión,
transacciones, ocupación, datos dañados, retirada por comprobante, revisión
manual expresa, lecturas tardías, descarga fallida y ambas vistas de comprobante.
Se ejecutan además los contratos de las entregas anteriores sin modificarlos.

El CI debe verificar la suite frontend completa, tipos, lint, 52 páginas,
backend, herramientas y análisis de seguridad. El navegador amplía a 532
comprobaciones en 40 grupos, preservando las 502 anteriores. Los 30 casos nuevos
usan IndexedDB nativo, dos archivos reales y 14 GET explícitos; no hay POST.
El laboratorio conserva los 33 escenarios y añade el recorrido de copia local.
Debe recuperar 53 tablas, 182 filas y cuatro documentos sin alterar el origen.

Antes de fusionar se cotejan los 23 artefactos por revisión/ejecución/tamaño/SHA256,
los registros de pruebas, capturas actuales, inventarios AMD64/ARM64, cierres
nativos y SARIF. Se conserva bundle, ZIP fuente, parche y sumas. La copia de
trabajo y los respaldos de entregas anteriores se mantienen intactos.
Después se verifican fusión normal, padres, árbol idéntico y sincronización 0/0.
La publicación posterior de main211 se informa por separado del CI del PR.

## Prueba de aceptación local

1. Con tu cuenta y una creación de resultado incierto, pulsa «Conservar clave
   en este navegador» y después «Conservar clave local». Guarda también su archivo.
2. Cierra la pestaña y abre nuevamente Nueva Orden con la misma cuenta.
3. Abre «Buscar creación por clave», «Recuperar clave de este navegador» y
   «Leer clave local». Verifica la clave y pulsa «Usar clave local para consultar».
4. Comprueba que la orden solo se consulta al pulsar «Consultar creación» y que
   el importe original no se presenta como cobro ni como precio vigente.
5. Desde un comprobante válido, revisa la copia y retírala expresamente. El
   recordatorio de la pestaña y la orden deben conservarse.
6. Para una referencia revisada sin comprobante disponible, guarda su archivo,
   confirma la revisión con un responsable y retírala localmente. Esto no cancela
   ni confirma la orden; no prepares otro envío basándote solo en esta retirada.
7. Prueba con otra cuenta y con tus dispositivos habituales. Registra navegador,
   rol, resultado y cualquier error sin enviar credenciales.

Estas pruebas del usuario y la infraestructura definitiva siguen pendientes;
los ensayos automatizados no sustituyen su aceptación.
