# Entrega 207: copias operativas de comprobantes de zonas

Las dos vistas de comprobantes permiten descargar una copia JSON únicamente
después de validar la respuesta completa para la cuenta y clave consultadas.
La vista de la mutación también exige la zona y revisión originales. La acción
es explícita, local y no consulta ni reenvía operaciones de negocio.

El formato `delivery360.zone-deletion-receipt` contiene versión y comprobante
completo del servidor: actor, clave, zona, revisión, fecha original y resultado.
Se diferencia del archivo de solicitud pendiente, cuyo importador lo rechaza.
No guarda credenciales, borradores, importes o campos arbitrarios. El nombre usa
solo la clave UUID validada. No añade firma digital ni convierte un archivo
editable en prueba de autenticidad: la verificación sigue siendo en línea con
la cuenta original. Tampoco sustituye las copias de seguridad.

El componente compartido verifica cuenta y rol al mostrar y al pulsar, y liga
la descarga a la generación de credenciales que recibió el comprobante. Los
errores permanecen acotados dentro del modal central y la notificación de éxito
usa el sistema existente. El enlace temporal se retira y su URL se revoca,
incluso si falla el clic del navegador. Controles y textos se adaptan a móvil.

Se amplía el laboratorio con un escenario de API real: solo acepta una zona de
prueba ya ausente y un comprobante previamente confirmado. Un POST explícito
con esa misma cuenta/clave/zona/revisión debe devolver exactamente el comprobante
original; luego verifica descargas reales a 320/390 px y denegación a otra cuenta.
Las tablas protegidas, incluida la de comprobantes, deben conservar sus hashes.
Este POST de prueba es independiente de las descargas; no es un reenvío de UI
ni se permite ejecutar una eliminación nueva en ese escenario.

CI conserva todos los recorridos anteriores y añade el trigésimo escenario
funcional y 18 comprobaciones sintéticas de navegador. Backend, API, SDK,
dependencias, migraciones, finanzas y OTP permanecen intactos. La integración
requiere CI completo aprobado y cerrar la publicación de la 206, main
`943392303a5ae4424ac04187607c88b1c5aa2457`, ejecución 50922060030.

El avance productivo conserva 22/35 criterios (63%). Continúan aceptación con
casos reales, servidor/dominio, TLS, secretos, proveedores y acuerdos SLO/RPO/RTO.
