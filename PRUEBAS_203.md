# Pruebas de la entrega203

Usar exclusivamente una zona descartable del laboratorio local y una cuenta
Gerente o Superadmin. No experimentar con zonas operativas.

1. Abrir el catálogo de zonas y preparar su eliminación. Conservar la clave.
2. Simular pérdida de respuesta después de enviar una vez. La pantalla debe
   mostrar resultado pendiente; cerrar el modal no habilita un nuevo envío.
3. Recargar la misma pestaña: debe recuperar cuenta/zona/revisión/clave y el
   bloqueo, sin nueva eliminación ni consulta de comprobante automática.
4. Pulsar Consultar comprobante. Un comprobante completo correcto confirma y
   retira la reserva;404, red fallida o identidad contradictoria la conservan.
5. Tras confirmar, actualizar el catálogo explícitamente. No se repite el POST.
6. Con otra cuenta no se muestra la clave original. Volver con su propietaria
   recupera la solicitud pendiente mientras la pestaña conserve su registro.
7. Probar almacenamiento rechazado o inválido solo con datos sintéticos. No se
   debe enviar un POST. No limpiar el registro de una solicitud real incierta
   para intentar eliminar de nuevo: investigar primero con el comprobante.

Pruebas automatizadas:

```sh
cd frontend
npm ci --no-audit --no-fund
npm run type-check
npm run lint
npm test -- --runInBand
npm run build
```

El CI conserva los330 casos anteriores y los16 de comprobantes202; añade12
escenarios de recarga/almacenamiento a320 y390px con API interceptada,6 POST
únicos y6 GET explícitos. Cada POST comprueba que la reserva ya existe y coincide.
Los casos de almacenamiento no envían ninguna eliminación. Capturas y resultados
se conservan en el artefacto production-browser-checks/zone-deletion-journal.
El laboratorio nativo y recuperación de202 permanecen íntegros. No afirmar
capacidad productiva a partir de pruebas locales ni atribuir una eliminación a404.
