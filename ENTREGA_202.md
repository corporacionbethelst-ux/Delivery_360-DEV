# Entrega202 — comprobantes de eliminación en la interfaz y recuperación verificable

La pantalla de zonas adopta el protocolo persistente de201. Al abrir la confirmación prepara una clave UUID segura, la muestra para conservarla y vincula el envío a usuario, zona y revisión original. Si el navegador no puede generar la clave, falla antes de escribir. Solo se realiza un POST por acción; una respuesta perdida conserva la operación bloqueada. No hay fallback hacia DELETE antiguo.

El diálogo ofrece «Consultar comprobante» como lectura explícita. Solo un comprobante completo de la misma clave, actor, zona y revisión confirma el resultado. Un404 no prueba que el envío terminó y mantiene el bloqueo. Un resultado confirmado no repite el envío aunque falle la actualización posterior del catálogo. La consulta de ficha existente se conserva y nunca atribuye por sí sola una eliminación.

El catálogo permite consultar por separado una clave conservada, incluso después de volver a entrar con la misma cuenta. Esta consulta solo realiza GET: no elimina, no reenvía y no autoriza una nueva eliminación. Presenta resultado y fecha en Caracas, oculta diagnósticos privados y descarta resultados tardíos al cerrar, cambiar de cuenta o cambiar credenciales. Los roles sin permiso no ven el control.

La barrera actual sigue siendo local a la pantalla. No se promete un diario persistente ni coordinación de pestañas: conservar la clave permite consultar el resultado, pero no demuestra que otro envío haya terminado. La adopción de barreras duraderas requiere un protocolo adicional y continúa pendiente. Los modales centrales, mensajes informativos y estructura colorida se conservan.

El laboratorio añade un escenario real con una zona marcada de prueba. Su comprobante inmutable se conserva deliberadamente para la copia y no se intenta borrar. Los hashes de las filas originales se comparan excluyendo únicamente ese nuevo comprobante identificado por actor y clave. Otro Gerente debe recibir un resultado no disponible. El ensayo de restauración compara el comprobante completo con la copia mediante GET y comprueba que las lecturas no cambien su tabla.

Se conservan todos los casos previos. La regresión de zonas actualiza sus ocho escrituras de eliminación al protocolo POST con clave, manteniendo los veinte casos y los acuses validados. Se añaden dieciséis escenarios sintéticos en320/390px y un escenario funcional(29 en total), además de contratos frontend y de recuperación. La suite completa, tipos, lint y artefactos se verifican antes de fusionar; los resultados finales se vinculan al PR.

No modifica backend, API, migraciones ni dependencias. Publicación201 debe quedar cotejada antes de integrar202. El avance productivo conserva22/35 criterios cerrados(63%): aceptación humana, infraestructura, proveedores y objetivos operativos siguen pendientes. Ver AVANCE_202.md.
