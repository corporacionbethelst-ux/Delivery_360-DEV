# Fase 6: proveedores habilitados

Base: fase 5 integrada mediante PR #499. Su CI y publicación de imágenes se
verifican antes de publicar este bloque. El cierre del PR registra fuente,
pruebas, artefactos e integración efectivos.

## Bloque técnico

- FCM: cada resultado requiere success booleano exacto y coherente con su error.
  Respuestas malformadas, propiedades fallidas o construcción de un lote fallida
  no borran aceptaciones confirmadas en otros elementos o lotes. Solo rechazo
  UnregisteredError explícito alimenta el contador de dispositivo inválido.
- Twilio: se exige identidad de mensaje y estado de salida reconocido. Un estado
  ausente, nuevo, entrante o malformado no acredita ENVIADO. Se mantienen timeout,
  transporte sin reintentos internos y el presupuesto existente de la cola.
- SMTP: aceptación de DATA separada de QUIT y cierre. Un fallo/timeout de limpieza
  no borra la aceptación, y close no oculta un fallo ni una cancelación original.
  QUIT utiliza solo el tiempo restante del presupuesto previo. Cancelaciones
  siguen propagándose; no hay promesa de entrega exactamente una vez.
- Contratos del SDK instalado ampliados, con transportes sustituidos, credenciales
  sintéticas, sockets bloqueados y contenedor sin red.
- Revisión offline de alcance propuesto contra el DTO de diagnóstico vigente:
  vocabulario cerrado, hash de entrada, estados coherentes y salida privada.
  Una selección vacía queda desconocida; nunca equivale a alcance aprobado.
- Inspección real de solo lectura en el laboratorio con cuatro identidades:
  Gerente/Superadmin autorizados, Operador/Repartidor y anónimo rechazados;
  misma imagen identificada y datos operativos protegidos sin cambios.

## Alcance y aceptación externa

Se consultó al negocio qué canales habilitar y el proveedor SMTP. Hasta contar
con esa decisión y configuración autorizada, no se activa SMTP/Twilio/Firebase
para destinatarios externos. IN_APP y el tratamiento de sus preferencias se
conservan. La ruta diagnóstica describe notificaciones omnicanal; no certifica
la configuración independiente del correo OTP ni recepción en bandeja.

Se mantienen efectivo USD/VES, transferencias y pago móvil con verificación
manual y devoluciones a moneda/tasa originales. Los bancos indicados son
referencias del circuito manual: no se simula una integración ni homologación
bancaria automática, fiscal, ERP o POS.

providers.scope-config y providers.homologation siguen **0/2**. Faltan selección,
configuración en destino y pruebas autorizadas de aceptación, rechazo, resultados
ambiguos, ciclo de destinatarios y conciliación/recepción de los canales elegidos.
Los SDK offline, SMTP loopback y diagnósticos no sustituyen esa evidencia.

Todavía no hay servidor/dominio. Preparación productiva **23/35 (66%)**, doce
criterios externos pendientes; no se conceden porcentajes por añadir código.
Cloud continúa sin arrancar; checkout, stash y respaldos locales quedan intactos.

Ver infrastructure/providers/README.md, backend/NOTIFICATION_PROVIDERS.md y
AVANCE_FASE_6.md.

La inspección tiene un escenario CI propio, con ventana de solicitudes aislada,
antes de los otros recorridos. Se conservan los cuatro benchmarks, sus cinco
minutos y el límite previo de 92 minutos del job. El resumen exige 50 escenarios;
un fallo/omisión de inspección impide aprobar el conjunto. Los fallos muestran
solo una etapa fija, sin excepciones, URLs, cuerpos o credenciales.
