# Alcance, configuración y homologación de proveedores

Este bloque prepara la revisión; no activa canales, instala credenciales ni
manda mensajes a personas. Las pruebas del SDK usan transportes sustituidos;
SMTP real se ensaya únicamente contra un sumidero TLS de loopback en memoria.

## Elegir el alcance

Negocio decide EMAIL/SMTP, SMS/Twilio y/o PUSH/FCM. Identificar proveedor de correo,
propósito, dominio remitente y destinatarios de prueba autorizados fuera del
repositorio. Una selección propuesta no constituye aprobación ni configuración.
Solo se homologan los canales elegidos, sin abrir otros por tener un SDK instalado.

El inbox IN_APP no demuestra entrega externa. Un UUID del navegador no es un
token FCM y no hay integración web Firebase real que pueda darse por instalada.
El correo OTP/recuperación de contraseña usa su transporte SMTP y habilitación
propios; el diagnóstico omnicanal no lo certifica. Revisar ambos propósitos si
se habilitan. No introducir datos privados en diagnósticos, capturas o JSON.

Se conserva el circuito financiero manual acordado: efectivo USD/VES,
transferencia y pago móvil, verificación independiente y devoluciones con tasa
original. Nombrar un banco no contrata una API. No hay homologación bancaria
automática, factura electrónica, ERP o POS acreditados por este bloque.

## Alcance inicial solicitado por negocio

El alcance de arranque acordado es IN_APP, EMAIL, SMS y WhatsApp. Correo, SMS y
WhatsApp aún necesitan proveedor/configuración autorizada y homologación real;
esta decisión de canales no activa envíos ni acredita recepción.

IN_APP, EMAIL y SMS existen en el modelo actual. WhatsApp es un requisito nuevo:
no figura en NotificationChannel, transportes, preferencias ni diagnósticos
actuales. Debe incorporarse su integración después de concretar el proveedor,
incluyendo persistencia compatible, plantillas/consentimiento, preferencias,
resultados ambiguos, límites y pruebas. No tratar SMS, PUSH ni instalar Twilio
como evidencia de soporte WhatsApp. PUSH/FCM no forma parte del alcance solicitado.

Los comandos actuales de diagnóstico solo aceptan EMAIL, SMS y PUSH. No añadir
WhatsApp a esos JSON ni marcar su configuración como aprobada mientras no exista
el contrato correspondiente. El pendiente de proveedores comprende esta
integración además de las credenciales y pruebas de los canales seleccionados.

## Revisar sin enviar

GET /api/v1/notifications/providers/diagnostics admite Gerente/Superadmin,
con JWT válido y respuesta no-store. Inspecciona configuración local y presencia
de SDK sin inicializar proveedores ni hacer peticiones externas. No comprueba
credenciales, cobertura, cuota, DNS, recepción ni titularidad de la cuenta.

provider_scope_review.py revisa una copia privada de ese DTO con hash independiente:

```bash
python scripts/provider_scope_review.py <diagnostico.json> --expected-diagnostics-sha256 <sha256:hex> --channel EMAIL --output <informe-nuevo.json>
```

--channel puede repetirse para los canales propuestos, sin duplicados. Sin selección,
locally_configured_selected es null. El formato es cerrado: tres proveedores,
códigos y estados fijos, fecha UTC, flags coherentes y ninguna credencial.
Solo se exportan nombres fijos, estados, hash y pendientes. La salida es exclusiva
600; un resultado local favorable nunca aprueba alcance ni homologación.
El hash liga bytes revisados; no autentica al productor del diagnóstico.

local_provider_readiness.py restringe el transporte al laboratorio marcado y
sus rutas de salud/login/perfil/diagnóstico. Comprueba imagen y cuatro cuentas
con identidad distinta, autorización y conservación de tablas operativas.
Solo modifica los metadatos de autenticación inherentes al login. Conserva un
hash canónico del DTO, no un supuesto hash del cuerpo HTTP original. En CI tiene
un paso independiente con --wait-request-window antes de los otros recorridos;
respeta la ventana vigente de 61 segundos. El recorrido siguiente también espera
su ventana propia. Se conserva en browser-real/providers/readiness.json.
No envía notificaciones ni invoca SDK.

## Aceptación, ambigüedad y limpieza

FCM acepta únicamente success booleano true sin excepción contradictoria. Si
un lote no se puede interpretar, sus tokens permanecen sin confirmación; otros
lotes válidos conservan sus aceptaciones. Solo success false con UnregisteredError
puede alimentar el contador de baja, con el mismo umbral y revisión de dispositivo.
No se deduce un ledger completo por dispositivo ni recepción desde el agregado.

Twilio exige SID y uno de accepted, scheduled, queued, sending, sent, delivered
o read. Estados entrantes, vacíos, desconocidos o malformados no confirman envío.
Incluso un estado conocido representa el resultado devuelto por el SDK, sin
implementar aquí callback, firma de webhook ni conciliación del proveedor.

SMTP distingue aceptación de DATA y limpieza de sesión. Un fallo de QUIT/close
no borra el acuse aceptado ni transforma un rechazo en éxito. QUIT conserva solo
el presupuesto restante; timeout antes del acuse sigue siendo fallo. Cancelación
se propaga y cierre fallido no la sustituye. Caída de proceso/SQL o cancelación
después de aceptación todavía puede dejar un resultado ambiguo. No se añaden
outbox, idempotencia externa ni garantía exactamente una vez.

## Ejercicio autorizado en destino

Después de definir canales y disponer del entorno, configurar credenciales con
el responsable fuera del repositorio. Verificar SDK/timeout, permisos, remitente,
TLS/certificados y dispositivos reales cuando corresponda. Probar un mensaje a
un destinatario autorizado, rechazo, cuota o caída y respuesta incierta; conservar
referencia de proveedor y contrastar recepción/reconciliación. No reenviar un
resultado ambiguo sin revisar sus efectos y presupuesto de reintento existente.

Probar también cambio/baja del destinatario, aislamiento de cuentas, opt-out
según el canal y ausencia de datos privados en logs. Revisar aceptación y recepción
como hechos diferentes. Conservar fallos y limitaciones; el responsable decide
providers.scope-config y providers.homologation con evidencia del destino real.
No se modifica automáticamente el catálogo de preparación productiva.
