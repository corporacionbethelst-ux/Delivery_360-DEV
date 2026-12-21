# Pruebas locales de la entrega202

Después de actualizar al commit integrado en main y reconstruir los servicios con el procedimiento habitual, entra como Gerente o Superadmin. Usa una zona nueva de prueba, sin órdenes ni repartidores asignados. No uses una zona operativa para este recorrido.

1. En `/manager/fleet/zones`, crea o identifica esa zona de prueba y abre su eliminación. Comprueba nombre e ID y conserva el texto completo de «Clave del comprobante» antes de confirmar.
2. Confirma una sola vez. El diálogo debe confirmar la eliminación y el comprobante; «Actualizar catálogo» consulta la lista sin volver a eliminar. La zona debe desaparecer.
3. En el catálogo, abre «Consultar comprobante de eliminación», pega la clave y pulsa «Buscar comprobante». Debe mostrar el ID de la zona eliminada y la fecha en Caracas. Abrir el diálogo o escribir la clave no debe consultar hasta pulsar el botón.
4. Cierra y vuelve a entrar con la misma cuenta; consulta la clave conservada. El comprobante debe seguir disponible. Este paso verifica acceso al resultado; no implica que exista un diario automático del navegador.
5. Con otra cuenta de Gerente o Superadmin, la misma clave no debe mostrar el comprobante del primer usuario. Con Operador, no deben aparecer controles de eliminación ni consulta privada de comprobantes.
6. Una clave incompleta debe mostrar un error privado sin envío. Un resultado no disponible no debe presentarse como eliminación confirmada, solicitud cancelada ni autorización para reintentar.

Ante una respuesta incierta, conserva la clave y usa «Consultar comprobante». Un404 puede corresponder a una solicitud todavía en curso. La barrera actual pertenece a la pantalla: no coordina recargas ni otras pestañas. No repitas la eliminación para intentar resolver esa incertidumbre.

Registra dispositivo, navegador, rol, resultado esperado/observado y fecha. No compartas tokens ni contraseñas. Este recorrido ayuda a revisar esta función; la aceptación global de operación, frontend y finanzas requiere también los demás flujos habituales documentados en AVANCE_202.md.
