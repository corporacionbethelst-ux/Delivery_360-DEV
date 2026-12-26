# Ronda funcional local: órdenes, OTP y dinero

Usa exclusivamente cuentas y datos de prueba. La guía está en
`/manager/admin/acceptance`, para Gerente o Superadmin. No ejecuta operaciones:
los vínculos de los casos llevan a sus pantallas habituales. Usa el perfil
habilitado para cada acción; si falta un permiso o canal, registra Bloqueado.

## Preparar y conservar la instancia

Sigue PRUEBAS_LOCALES.md para actualizar main sin sobrescribir cambios y arrancar
el laboratorio aislado. Desde la raíz, los comandos son:

```bash
python scripts/local_test.py init
python scripts/local_test.py up
python scripts/local_test.py check
git rev-parse HEAD
```

Si ya existe un laboratorio, conserva su configuración, credenciales y volúmenes;
`init` reutiliza la configuración existente. No borres datos para repetir la ronda.
Comprueba que el SHA corresponde a la versión realmente arrancada: el centro
solo registra una declaración, no autentica la imagen. Las credenciales locales
se consultan de forma privada con `python scripts/local_test.py credentials`.
No copies su salida a informes, capturas, Git o conversaciones.

Abre perfiles separados para administración, otro responsable de verificación y
repartidor. En Aceptación local introduce SHA completo, equipo y navegador con
su versión. Inicia la ronda. Antes de navegar o cerrar sesión descarga el informe:
el borrador vive en la pestaña y desaparece cuando cambia la sesión. Para retomarlo
usa la misma cuenta, revisión, equipo y navegador, según ACEPTACION_LOCAL.md.

## Recorrido prioritario

| Caso existente | Acción y comprobación |
| --- | --- |
| fin.bcv | Comprueba referencia BCV verificada y fecha; la base es USD. Revisa la cotización VES conservada en cada operación. Cotización no equivale a cobro. |
| op.create | Crea la orden A con datos de prueba. Revisa detalle, artículos, envío y total; recarga y comprueba persistencia sin repetir el envío. |
| op.assign | Asigna la misma A a un repartidor habilitado y vehículo disponible. Comprueba sus identidades y el detalle desde los perfiles autorizados. |
| op.deliver | Con el repartidor prueba rechazo de OTP incorrecto y entrega con el código autorizado del destinatario de prueba. Confirma estado final. |
| fin.cash | Registra abonos de prueba USD/VES sin exceder el total; usa pagos parciales u órdenes diferentes. Contrasta estado, moneda, tasa e importe. |
| fin.mobile | Prueba transferencia o pago móvil y revisión por otro responsable cuando corresponda. Un cobro pendiente no está acreditado. No hay confirmación automática de banco. |
| fin.refund | Usa una orden B distinta, cancelada o fallida, con cobro verificado. Solicita, autoriza, declara ejecución y verifica con los perfiles habilitados. Mantén moneda y tasa originales. |
| fin.reconcile | Compara el mismo snapshot del libro y los CSV: USD/VES, pendientes/verificados, cobros y devoluciones. El saldo del repartidor no representa cobros de clientes ni utilidad. |

El destinatario de prueba puede recibir el OTP mediante «Enviar OTP por correo»
en Órdenes si el correo saliente está configurado. Si falta código autorizado o
canal, marca Bloqueado con una observación sin datos privados. No omitas la
protección, no cambies la base ni incluyas OTP en informes o capturas compartidas.
No uses la orden A entregada para simular el requisito de devolución de B.

Los ocho casos tienen navegación al caso existente y «Revisar próximo caso
prioritario» enfoca el primero que no esté conforme, incluso si un filtro lo
ocultaba. Navegar no modifica declaraciones. Un fallo sigue pendiente de revisión;
no lo conviertas en conforme para avanzar. La ronda completa mantiene quince:
revisa también incidencias, turnos y los cinco recorridos de interfaz, incluidas
sesiones, recuperación, mensajes y dispositivos habituales.

## Conservar evidencia y revisar

Registra Conforme declarado, Falló o Bloqueado según lo observado; estos dos
últimos requieren observación. No incluyas IDs de clientes, referencias de órdenes,
teléfonos, cuentas bancarias, credenciales ni códigos en los campos o el JSON.
Conserva evidencias saneadas por separado, asociadas a caso y revisión. El informe
no firma al autor ni prueba por sí solo que un cobro o entrega haya ocurrido.

Descarga incluso una ronda parcial y verifica que el archivo existe antes de salir.
Desde el mismo repositorio revisa su estructura con una salida nueva y privada:

```bash
python scripts/local_acceptance.py /ruta/privada/informe.json \
  --expected-revision SHA_COMPLETO_DE_LA_VERSION_PROBADA \
  --output-dir /ruta/privada/revision-nueva
```

El directorio padre debe existir. La herramienta no sobrescribe evidencia previa
ni aprueba aceptación. `ready_for_review` solo indica quince conformes declarados;
`acceptance_verified` y `changes_readiness` siguen falsos. El revisor debe contrastar
versión, resultados y evidencia; los resultados del CI se distinguen de la ronda
humana. No subas informes reales a Git o a artefactos públicos.

El avance continúa en 22/35 (63%). Cerrar con evidencia y responsables los tres
criterios de operación, dispositivos y finanzas permitiría llegar a 25/35 (71%);
requiere completar y aceptar los quince casos, no solo navegar la guía.
