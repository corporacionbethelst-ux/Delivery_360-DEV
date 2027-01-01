# Ronda local de aceptación de operación, interfaz y finanzas

## Alcance y límites

La ronda conserva los 15 casos de `frontend/src/data/production-acceptance.json`.
La ejecución nativa se realiza contra la API, PostgreSQL, Redis y frontend reales
del laboratorio marcado creado por `scripts/local_test.py`, con cuentas sintéticas
y perfiles separados. No utiliza cuentas, dinero ni datos de clientes reales.

La cobertura automatizada apoya la aceptación de los responsables, pero no
sustituye su revisión ni el uso de sus dispositivos habituales. El registro de
preparación permanece en 23/35: las tres aceptaciones siguen pendientes hasta
contar con evidencia y aprobación responsable. No se generan declaraciones
humanas con resultados aprobados.

## Correcciones de esta ronda

- Cobros y devoluciones muestran errores de consulta y validación en un diálogo
  central con cierre explícito. Los errores de una confirmación abierta permanecen
  dentro de esa confirmación. Cerrar un aviso no consulta, envía ni repite acciones.
- Las confirmaciones financieras tienen altura acotada y desplazamiento para que
  los botones sigan accesibles en vertical y horizontal.
- Cambiar importe, moneda, medio, cotización, caja o referencia de una declaración
  exige confirmar nuevamente que se recibió el importe. Al pasar de USD a pago
  móvil se limpia el importe USD anterior antes de registrar VES.
- Se conserva la recuperación de respuestas perdidas, la revisión independiente,
  las claves originales, los permisos y la contabilidad exacta.

## Cobertura técnica por caso

| Caso | Recorrido automatizado de apoyo |
| --- | --- |
| op.create | Formulario real, precio exacto y una creación recuperada tras perder respuesta. |
| op.assign | Elegibilidad documental, asignación real y lectura operativa de ubicación. |
| op.deliver | OTP ausente e incorrecto rechazados, entrega autorizada, bono único y SMTP local con TLS. |
| op.incident | Incidencias, cancelación autorizada y conservación de efectos de negocio. |
| op.shift | Creación, recuperación, inicio/fin, cancelación y asistencia sin duplicados. |
| ui.desktop | Listados, filtros, detalle, exportaciones y recuperación de lecturas. |
| ui.mobile | Formulario en 390x844, 320x844, 844x390 y 568x320; confirmaciones financieras en vertical y horizontal. |
| ui.feedback | Errores financieros centrados, cancelación sin escritura y confirmación de entrega por encima de avisos. |
| ui.sessions | Perfiles separados, cierre de sesión, retirada de credenciales y nuevo acceso. |
| ui.recovery | Una creación real con respuesta perdida; consulta del comprobante original y diferencia con el precio actual. |
| fin.bcv | Tasas sintéticas explícitas, redondeo exacto y conservación de cotizaciones. |
| fin.cash | Efectivo USD y VES, importes recibidos, revisión independiente y repetición sin duplicación. |
| fin.mobile | Transferencia VES y pago móvil VES, referencia única y rechazo de autoverificación. |
| fin.refund | Misma moneda y tasa originales, ejecución y verificación independientes, reservas ante ambigüedad. |
| fin.reconcile | Libro de clientes y reportes contables separados, CSV del mismo snapshot y monedas originales. |

El ciclo OTP de entrega y el ensayo SMTP son recorridos técnicos separados:
no se afirma que el código usado para completar la entrega proceda de un correo
externo. La tasa sintética no acredita la tasa BCV real del día. Las pruebas de
transferencia y pago móvil registran comprobaciones manuales sintéticas; no
ejecutan transferencias bancarias.

## Ejecutar y revisar

El CI conserva todos los escenarios previos y añade las comprobaciones a sus
recorridos nativos existentes. El resumen de la ronda corre después de esos
recorridos y de recuperación; una omisión, fallo o evidencia faltante impide
aprobar su cobertura técnica.

En la configuración de pruebas local del repositorio, ejecutar los comandos de
`.github/workflows/ci-cd.yml`, trabajo `local-functional-test`, en su orden.
No ejecutar estos ensayos sobre una instalación de clientes: las escrituras solo
están autorizadas tras verificar el marcador del laboratorio dedicado.

Al finalizar, el artefacto `local-functional-browser-attempt-N` incluye
`acceptance-round/results.json`: revisión de fuente, ejecución CI, los 15
identificadores, dependencias, hashes de los resultados leídos, casos bloqueados
o fallidos y la indicación explícita de aceptación humana pendiente.

El resumen no basta por sí solo: revisar también los resultados y capturas
citados y el estado del trabajo CI de esa misma revisión. No mezclar archivos de
ejecuciones distintas ni tratar un resultado ausente como éxito.

## Cierre responsable pendiente

Operación debe revisar sus cinco casos; el usuario debe completar los cinco de
interfaz en sus dispositivos habituales; administración debe aprobar sus cinco
recorridos y conciliación. Usar `/manager/admin/acceptance` para registrar solo
lo efectivamente probado y descargar la declaración de cada responsable.

Las capturas e informes compartidos deben omitir contraseñas, tokens, códigos OTP
y datos bancarios privados. Los fallos descubiertos se corrigen y repiten antes
de aprobar el criterio correspondiente.

## Revisión previa preservada

Base: fase 11, PR #505, main
`7a5f30b280054c095fb4a379646f970ba3482517`.
Su publicación CI/CD `53101131794` terminó correctamente, incluidos los trabajos
de construcción, publicación y comprobación de inventario. Este bloque parte de
esa revisión y conserva sus commits; no modifica la copia local desconectada.

## Conservar los resultados durante la revisión
La ronda muestra si hay cambios pendientes de guardar. Descarga el informe JSON,
comprueba que el archivo existe y confirma «He guardado el informe JSON
actualizado». La aplicación no puede comprobar que el navegador haya guardado
el archivo. Descargar el recorrido o el plan de cierre no conserva todas las
observaciones; tampoco confirma una aceptación.

Cambiar cualquier resultado u observación vuelve a requerir una copia
actualizada. Al retomar un JSON revisado, su contenido ya dispone del archivo
original; los cambios posteriores necesitan otra descarga. Cancelar la salida
desde un enlace de la aplicación conserva el borrador. Recargar o cerrar puede
mostrar la confirmación propia del navegador. El historial, cierres forzados y
suspensión del navegador móvil no garantizan un aviso: guarda el archivo antes
de salir. El borrador y sus confirmaciones permanecen solo en memoria; cerrar
sesión o cambiar de cuenta retira los datos privados.

Para la revisión humana prevista: PC con Windows y Chrome, anotando su versión;
Android con Chrome puede añadirse como otra ronda con su propia identificación.
Las pruebas automatizadas con tamaños móviles no sustituyen esos dispositivos.

## Conservar enlaces financieros desde otros dispositivos
En el registro conservado de un cobro o una devolución, «Copiar enlace» muestra
un aviso informativo solo si el navegador confirma la copia. Si no dispone de
portapapeles, rechaza el permiso o no responde, se ofrece un campo de solo
lectura en un modal central: selecciona el enlace y cópialo con Ctrl+C o con la
opción Copiar del móvil.

El enlace contiene la ruta del detalle y el identificador de ese registro; se
omiten el resto de parámetros y el fragmento de la dirección. Consérvalo de
forma privada. Abrirlo exige la autorización habitual y solo consulta el
registro: no acredita ingresos ni repite cobros o devoluciones. Cerrar el modal
no realiza ninguna operación financiera.

La espera limitada se refiere a la interfaz. Una escritura de portapapeles ya
iniciada pertenece al navegador y no puede revocarse; una respuesta tardía no
genera nuevos avisos ni reintentos. Cambiar de sesión, orden o registro retira
el modal y evita aplicar resultados anteriores a la nueva pantalla.
