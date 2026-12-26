# Entrega 297: OTP recibido en un buzón local privado

La validación funcional local añade un canal de correo opcional con Mailpit fijado
por digest, STARTTLS, autenticación, CA verificada y buzón protegido en loopback.
No requiere claves de proveedores externos. Conserva certificados, credenciales,
mensajes y datos entre activaciones; el canal queda apagado por defecto.
La configuración afecta solo a la API del laboratorio marcado y conserva el setup
con correo desactivado. El backend y su transporte SMTP no se modifican.

El centro de aceptación incorpora ayuda modal para localizar el OTP autorizado,
con instrucciones de destinatario/canal y bloqueo si falta el código. Restaura foco
al cerrar y se retira con la sesión. Se conservan los quince casos, el catálogo,
el formato de informe y la navegación anterior sin escrituras de negocio.

Se añaden pruebas de configuración privada y rollback, validación real de SMTP/TLS,
comprobaciones de modal en móvil/escritorio y un escenario de correo en el CI con
comparación de las treinta tablas protegidas. No completa entregas ni acredita
saldos; esos recorridos permanecen en los ensayos anteriores. Se añade auditoría
del runtime mínimo local, construido solo con el ejecutable estático del origen
fijado sobre scratch. Se excluyen del runtime los paquetes Alpine/BusyBox que no
necesita, manteniendo el escaneo completo del resultado y los controles anteriores.

La publicación 296 debe cerrarse independientemente antes de aplicar estos cambios.
El CI y las evidencias de la revisión publicada siguen siendo obligatorios antes
de integrar. La publicación de imágenes propia se controla por separado después.
Ver CORREO_LOCAL_297.md y AVANCE_297.md. Preparación: 22/35 (63%), trece cierres externos.
