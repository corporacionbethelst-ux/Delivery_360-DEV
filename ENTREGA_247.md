# Entrega 247: registro explícito y consulta del original

Ruta optativa `/manager/fleet/vehicles/registration`, diseño colorido y confirmación central antes del POST. Reserva clave antes de enviar, bloquea doble clic y descarta respuestas de otra sesión. Recupera por GET sin reenviar; un reintento requiere revisión expresa y conserva la misma clave incluso después de recargar. Muestra la información original separada del inventario actual. Retira el recordatorio únicamente con comprobante coincidente y confirmación; el servidor conserva su historia.
