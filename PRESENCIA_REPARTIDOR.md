# Prueba local de conexión y ubicación del repartidor

Usa una cuenta de repartidor activa con sus documentos aprobados. La autorización
del servidor sigue siendo obligatoria; esta entrega no permite saltarse su revisión.

1. En `/rider`, permite ubicación y pulsa **Conectarse**. Debe confirmar ubicación
   antes de anunciar que estás en línea. Si el perfil ya estaba en línea, muestra
   **En línea; ubicación pausada**: pulsa **Activar ubicación** o **Desconectarse**.
   Abrir el panel no recoge GPS ni cambia disponibilidad. Un error usa modal central.
2. En una conexión lenta, pulsa **Desconectarse** mientras haya un heartbeat
   pendiente. El botón queda ocupado y anuncia confirmación de desconexión. La
   petición offline se envía después de terminar el transporte GPS pendiente.
3. Si se pierde la respuesta offline, debe aparecer **Desconexión sin confirmar**,
   con **Reintentar desconexión**. Recupera la red y reintenta. Solo un ACK con
   `is_online:false` muestra desconexión confirmada y su aviso inferior derecho.
4. Cierra la página o cambia de cuenta mientras el navegador obtiene ubicación.
   Un callback tardío no debe iniciar otra petición ni watcher para la cuenta
   anterior. La petición HTTP que ya salió puede terminar en el servidor.
5. Comprueba 320 y 390 px: actualizar y conectar/desconectar/reintentar deben poder
   leerse y pulsarse completos. Los errores se reconocen en el modal central;
   las confirmaciones informativas aparecen abajo a la derecha.

Los callbacks automáticos del watch admiten un envío cada 15 s desde su inicio,
con una petición en vuelo como máximo. Un 429 consume ese intervalo; no se
reintenta automáticamente ni se guarda una cola de ubicaciones antiguas. El
próximo callback admitido lleva su posición nueva. Las conexiones manuales
requieren una posición y confirmación nueva; no publican éxito con una respuesta
retirada por cambio de sesión. Actualizar las cifras no reabre el GPS desconectado.

La prueba Chromium `frontend/e2e/rider-presence.browser.py` sirve exclusivamente
contra localhost y usa API/GPS sintéticos. Cubre el frontend de producción y
publica resultados y capturas; no constituye un ensayo de GPS real ni de carga
productiva. Los 61 contratos Jest comprueban además fallos, fallback, reloj monotónico,
retiro de cuenta, renovación de tokens y desmontaje/StrictMode.

Continúan pendientes la aceptación en teléfonos/navegadores habituales, la carga
mixta representativa de 50 repartidores, SLO acordados y hardware definitivo. La
serialización cliente no garantiza el orden final en servidor si una petición
admitida pierde su ACK; tampoco coordina varios dispositivos del mismo repartidor.
