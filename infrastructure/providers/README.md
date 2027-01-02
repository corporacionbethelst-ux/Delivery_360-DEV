# Alcance, configuración y homologación de proveedores

Este bloque prepara la revisión; no activa canales, instala credenciales ni
manda mensajes a personas. Las pruebas del SDK usan transportes sustituidos;
SMTP real se ensaya únicamente contra un sumidero TLS de loopback en memoria.

## Elegir el alcance

Negocio solicitó IN_APP, EMAIL/SMTP, SMS/Twilio y WhatsApp/Meta desde el inicio. PUSH/FCM permanece compatible fuera de ese alcance. Identificar proveedor de correo,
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

## Imagen con SDK de Twilio y prueba de transportes

La publicación del backend selecciona explícitamente NOTIFICATION_PROVIDERS=true:
el perfil providers contiene 105 paquetes fijados con hashes, incluido Twilio
9.12.0. Conserva las versiones compartidas con el perfil base de 73 paquetes.
Meta utiliza HTTPX 0.27.0, que ya forma parte de la base. El perfil también
incluye el SDK FCM heredado; instalarlo no selecciona PUSH como canal de arranque.

Antes de integrar se comprueban ambos perfiles y arquitecturas. Después de
publicar, CI vuelve a leer la imagen por su digest inmutable, compara el
inventario completo con el lock providers y ejecuta el contrato sin red en
AMD64 y ARM64, como usuario sin privilegios y con filesystem de solo lectura.
Los resultados se conservan en published-runtime-inventories junto a los
inventarios, con el SHA y el manifiesto de imágenes de esa ejecución.

La prueba usa los SDK instalados, configuración sintética y transportes
sustituidos. Comprueba estados Twilio, ausencia de SID, teléfono inválido,
429, timeout, limpieza después del acuse y pausa; también el transporte de
plantillas Meta, acuse inválido, rechazo, resultado incierto y pausas. El
revisor exige todos los casos y network_calls=0. El resultado conserva
external_delivery_verified=false: aún requiere homologación de cuentas,
remitentes, plantillas y recepción real.

Para preparar la imagen en tu instalación local:

```bash
docker compose -f docker-compose.yml -f infrastructure/providers/compose.providers.example.yml config --quiet
docker compose -f docker-compose.yml -f infrastructure/providers/compose.providers.example.yml build backend
```

La extensión solo selecciona dependencias de construcción; no contiene
credenciales. Para incorporar además las variables Meta, añadir
-f infrastructure/providers/compose.whatsapp.example.yml a ambos comandos.
El arranque con credenciales y destinatarios reales corresponde al ejercicio
autorizado descrito al final de este documento.

Para ejecutar el contrato localmente desde una terminal Bash/WSL con Docker
Linux, construir una imagen de prueba y revisar su informe:

```bash
docker build --build-arg NOTIFICATION_PROVIDERS=true -t delivery360-backend:provider-check backend
docker run --rm --platform linux/amd64 --network none --read-only --cap-drop ALL --security-opt no-new-privileges \
  -e PYTHONPATH=/app -e ENVIRONMENT=testing \
  -e DATABASE_URL=postgresql://offline:offline@127.0.0.1:1/offline \
  -e SECRET_KEY=ci-only-synthetic-signing-key-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx \
  --mount type=bind,src="$PWD/scripts/check_notification_runtime.py",dst=/checks/check_notification_runtime.py,readonly \
  -w /tmp delivery360-backend:provider-check python /checks/check_notification_runtime.py --expected providers > provider-contract.json
python scripts/verify_provider_contract.py --expected providers --platform linux-x86_64 --report provider-contract.json
```

Los valores offline del comando pertenecen solo al proceso de prueba; el
revisor comprueba 17 casos y no solicita credenciales reales. Para ARM64,
construir y ejecutar con --platform linux/arm64 y revisar linux-aarch64.


## Alcance inicial solicitado por negocio

El alcance de arranque acordado es IN_APP, EMAIL, SMS y WhatsApp. Correo, SMS y
WhatsApp aún necesitan proveedor/configuración autorizada y homologación real;
esta decisión de canales no activa envíos ni acredita recepción.

WhatsApp usa la API oficial de Meta; SMS conserva Twilio. Se añade el valor
WHATSAPP al enum de PostgreSQL mediante una migración aditiva, sin reescribir
historial ni activar preferencias existentes. La migración confirma el nuevo
valor antes de usarlo. Su downgrade se bloquea para conservar datos y evitar
una reconstrucción destructiva del enum. Un retorno de aplicación conserva la
base ampliada y requiere compatibilidad con WHATSAPP; no ejecutar una versión
que desconozca ese valor mientras haya filas que lo utilicen.

WHATSAPP_ENABLED queda false. Configurar fuera del repositorio el token, el ID
numérico del número remitente y una versión Graph vigente elegida explícitamente.
No se adivina una versión ni se acepta una URL alternativa.
Para la instalación local con Compose se ofrece una extensión sin valores de
credenciales, manteniendo el archivo base:

```bash
docker compose -f docker-compose.yml -f infrastructure/providers/compose.whatsapp.example.yml config --quiet
docker compose -f docker-compose.yml -f infrastructure/providers/compose.whatsapp.example.yml up -d backend
```

La configuración usa las cuatro variables WHATSAPP_* de .env.example o del
entorno privado; no publicar el archivo privado ni la salida de config sin
--quiet. En Kubernetes, el backend ya consume su secreto runtime mediante
envFrom: configurar allí esas variables solo tras la autorización y homologación. El transporte usa
TLS, timeout y concurrencia acotados, sin proxy ambiental, redirecciones ni
reintentos HTTP. Ninguna credencial aparece en diagnósticos o recibos.

La plantilla activa de Delivery360 debe tener code igual al nombre aprobado en
Meta y language igual a su idioma aprobado. Esta integración admite exactamente
un parámetro de cuerpo: el texto renderizado de body_template, de 1 a 1024
caracteres, sin truncamiento. La plantilla aprobada en Meta debe corresponder a
ese formato. No soporta parámetros de cabecera, botones, adjuntos ni mensajes de
texto libre; esas variantes necesitarían un contrato específico y homologación.

Un teléfono E.164 no acredita permiso. Cada usuario debe guardar explícitamente
enabled=true para WHATSAPP y el evento concreto en sus propias preferencias.
Ausencia de fila y enabled=false bloquean el canal incluso cuando se solicita
expresamente al servicio. Se vuelve a comprobar al despachar; no se heredan
preferencias de EMAIL/SMS/PUSH ni de otro usuario/evento. Los eventos gestionados
de asignación, cierre y pago conservan su recibo interno y canal principal; pueden
añadir WhatsApp únicamente con el conector habilitado y ese permiso vigente.

## Revisar sin enviar

GET /api/v1/notifications/providers/diagnostics admite Gerente/Superadmin,
con JWT válido y respuesta no-store. Inspecciona configuración local y presencia
de SDK sin inicializar proveedores ni hacer peticiones externas. No comprueba
credenciales, cobertura, cuota, DNS, recepción ni titularidad de la cuenta.

Sin query, el endpoint conserva los tres proveedores heredados. Con
?include_whatsapp=true devuelve además META/WHATSAPP. El frontend solicita esa
vista ampliada y el revisor acepta ambos contratos, pero no puede seleccionar
WhatsApp si el diagnóstico carece de él. Un canal pausado sigue sin habilitarse.

provider_scope_review.py revisa una copia privada de ese DTO con hash independiente:

```bash
python scripts/provider_scope_review.py <diagnostico.json> --expected-diagnostics-sha256 <sha256:hex> --channel EMAIL --output <informe-nuevo.json>
```

--channel puede repetirse para los canales propuestos, sin duplicados. Sin selección,
locally_configured_selected es null. El formato es cerrado: tres proveedores heredados o cuatro con WhatsApp,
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

## Acuse Meta y resultados inciertos

Un acuse Meta solo se acepta con messaging_product=whatsapp, exactamente un
mensaje y un identificador wamid válido, sin error contradictorio. ENVIADO indica
aceptación de Meta; delivered_at sigue vacío. No se implementa aquí webhook de
entrega ni verificación de firma: no se afirma recepción por el teléfono.

Antes del intento se confirma una reserva SQL durable. Si hay timeout,
cancelación, caída o pérdida del commit del acuse, el registro permanece retenido
como aceptación incierta, sin reintento automático. Un segundo trabajador no lo
vuelve a enviar. Los eventos gestionados conservan su revisión gerencial
existente; los registros genéricos retenidos requieren revisión técnica sin
reenvío desde esta pantalla. No se garantiza exactamente una entrega externa.
El historial WhatsApp no admite borrar ni marcar como leído; el inbox privado
presenta solo estado y referencia segura, nunca payload, token o teléfono.

## Ejercicio autorizado en destino

Después de definir canales y disponer del entorno, configurar credenciales con
el responsable fuera del repositorio. Para Meta, aprobar antes la plantilla, el
remitente y el permiso del destinatario; para SMS mantener la cuenta Twilio. Verificar SDK/timeout, permisos, remitente,
TLS/certificados y dispositivos reales cuando corresponda. Probar un mensaje a
un destinatario autorizado, rechazo, cuota o caída y respuesta incierta; conservar
referencia de proveedor y contrastar recepción/reconciliación. No reenviar un
resultado ambiguo sin revisar sus efectos y presupuesto de reintento existente.

Probar también cambio/baja del destinatario, aislamiento de cuentas, opt-out
según el canal y ausencia de datos privados en logs. Revisar aceptación y recepción
como hechos diferentes. Conservar fallos y limitaciones; el responsable decide
providers.scope-config y providers.homologation con evidencia del destino real.
No se modifica automáticamente el catálogo de preparación productiva.
