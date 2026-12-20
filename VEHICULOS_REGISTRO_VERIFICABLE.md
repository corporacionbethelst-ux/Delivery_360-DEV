# Registro de vehículos: confirmación y revisión manual

1. Entra con Gerente o Superadmin y abre Flota → Nuevo vehículo.
2. Completa identificación, seguro opcional y notas. Los espacios de la placa
   se eliminan y sus letras pasan a mayúsculas; modelo y color se recortan.
3. Pulsa «Guardar Vehículo». El formulario congela los campos y admite un único
   envío mientras se obtiene el resultado.
4. El éxito aparece solo si el servidor devuelve un vehículo completo con
   identidad/revisión válidas, estado ACTIVO y todos los valores enviados.
   «Volver al catálogo» permite salir cuando termines de revisar.

Si aparece «Revisar resultado del registro», no vuelvas a crear el mismo vehículo
sin revisar. Cerrar el modal conserva el bloqueo. «Revisar resultado» vuelve a
abrirlo y «Ir al catálogo» permite buscar manualmente la placa. El catálogo
muestra su estado actual: encontrar una placa no prueba que el envío anterior
la creara. No encontrarla en una consulta tampoco prueba que la creación fallara.
No hay búsqueda automática ni reenvío de la solicitud anterior.

Salir de la página o recargar descarta el borrador y su bloqueo local. Este
control no coordina pestañas ni sustituye un comprobante persistente del servidor.
La unicidad de placa y los permisos existentes continúan siendo la protección
del backend. La recuperación de resultados ambiguos sigue siendo manual.

El conflicto de placa reconocido y los rechazos de validación 400/422 permiten
corregir el borrador. Otros rechazos, incluido un 409 sin código conocido,
requieren revisión. Un rechazo de acceso retira el formulario y sus datos.
Al cambiar de usuario, rol o credenciales empieza un formulario nuevo; una
respuesta tardía del anterior no muestra éxito ni navega en la nueva sesión.

Pruebas: VehicleCreateOutcome.test.ts y VehicleCreateRecovery.test.tsx (53
contratos); vehicle-create.browser.py (diez escenarios móviles sintéticos,
diez POST, cero GET automáticos de vehículos, doce capturas). El último verifica
contención horizontal, centrado del modal y botones visibles sin obstrucciones.
La API sintética del ensayo no escribe datos de negocio reales.
