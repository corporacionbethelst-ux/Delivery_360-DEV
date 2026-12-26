# Buzón privado de pruebas para el OTP

Este buzón opcional funciona exclusivamente con el laboratorio de PRUEBAS_LOCALES.md.
Captura mensajes dentro de Docker; no reenvía correo a proveedores externos.
El transporte SMTP usa STARTTLS, autenticación y certificado verificado. La interfaz
del buzón requiere credenciales propias y solo se publica en 127.0.0.1.
No configura el correo productivo ni acredita homologación de proveedores.

## Activar sin borrar datos

Desde main actualizado, conserva primero cualquier cambio local. Arranca el laboratorio:

```bash
python scripts/local_test.py init
python scripts/local_test.py up
python scripts/local_test.py check
python scripts/local_mail.py up
python scripts/local_mail.py check
```

La primera activación descarga Mailpit 1.35.1 fijado por digest y construye un
runtime mínimo con su ejecutable estático sobre `scratch`. No incorpora Alpine,
BusyBox, shell ni gestor de paquetes. El CI audita el runtime resultante sin
excluir vulnerabilidades. La receta no descarga paquetes durante la construcción.
Después genera
material TLS dentro del backend existente y conserva la configuración privada en
`.delivery360-testing/mail/`. Recrea únicamente la API del laboratorio para aplicar
el canal local; no ejecuta migraciones, setup ni vuelve a sembrar cuentas.
La web y los volúmenes originales permanecen. Las siguientes activaciones reutilizan
certificados, credenciales y mensajes; no hay una contraseña universal.

El buzón usa por defecto <http://127.0.0.1:3099>. Antes de la primera activación puedes
elegir otro puerto: `python scripts/local_mail.py up --port 3100`.
El puerto debe diferir de los puertos web/API y de los reservados del entorno.
Si la instancia ya está configurada conserva su puerto original.
Consulta sus credenciales solo en tu terminal privada:

```bash
python scripts/local_mail.py credentials
```

No pegues esa salida en Git, informes, capturas o conversaciones. El buzón contiene
correos de todos los destinatarios de esta instancia de prueba; úsalo solo con
datos sintéticos y acceso de responsables autorizados. No habilites este servicio
en compose productivo ni publiques su puerto en interfaces externas.

## Recibir y usar el OTP

1. En la aplicación, usa una orden de prueba con correo válido del destinatario,
   repartidor asignado, entrega configurada con OTP y estado **En ruta**.
2. Como Gerente o Superadmin, usa **Enviar OTP por correo** en Órdenes. Un mensaje
   aceptado confirma recepción por el servidor SMTP; revisa también el buzón.
3. Abre el buzón privado y localiza el mensaje de esa orden y destinatario. Obtén
   el código del mensaje recibido, no de consultas de base de datos.
4. Usa el código vigente en la pantalla de entrega. Mantén perfiles separados para
   administración y repartidor. No copies códigos a la ronda de aceptación ni a
   capturas compartidas. El reenvío conserva los controles y el plazo de espera.
5. Si falta el canal, el destinatario o el mensaje, registra **Bloqueado** con una
   observación sin datos privados. No desactives OTP ni fuerces estados.

La ayuda **¿Dónde recibo el OTP de prueba?** del centro de aceptación explica el
recorrido en un modal central. Al cerrar vuelve el foco al botón; al desaparecer
la sesión también se retira el modal y la ronda privada.

## Desactivar y recuperar la configuración base

```bash
python scripts/local_mail.py disable
```

Recrea la API con correo desactivado y detiene solo el buzón. Conserva mensajes,
certificados, credenciales y los datos del laboratorio. Mientras esté activado,
`local_test.py up` incluye el canal local y `local_test.py down` detiene sus
contenedores conservando los volúmenes; el inicializador mantiene correo apagado.
Si falla una activación después de cambiar la API se intenta restaurar la
configuración anterior, manteniendo los archivos para revisión. Una configuración
incompleta o manipulada se rechaza sin reemplazar claves ni credenciales.

El material TLS tiene vigencia de un año. No distribuyas la clave privada ni
instales su CA en el sistema operativo: solo se añade confianza al contenedor API
de esta instancia local, conservando sus raíces habituales. El buzón es diagnóstico;
sus mensajes no forman parte del ensayo de recuperación de PostgreSQL/documentos.
Guarda por separado evidencia saneada y los informes de aceptación necesarios.

## Ensayo automático y alcance

El CI ejecuta `local_mail_probe.py` con marca de instancia y revisión esperadas.
Verifica TLS y autenticación, rechazo de CA desconocida y acceso anónimo, rol de
envío, reenvío acotado, correo recibido y OTP leído solo del buzón. Rechaza un código
incorrecto por HTTP y valida el recibido con el validador compartido sin completar
la entrega ni acreditar dinero. El ciclo completo de órdenes sigue en los ensayos
anteriores. Retira únicamente la orden/entrega nuevas y sus propios eventos de
correo; compara las treinta tablas operativas protegidas y desactiva el canal.
No publica mensajes, códigos, credenciales ni identidades de la prueba.

La aceptación de responsables y el entorno definitivo siguen pendientes. Completa
los quince casos de VALIDACION_FUNCIONAL_296.md; ocho recorridos prioritarios o un
ensayo automático aprobado no cierran criterios. Preparación actual: 22/35 (63%).
