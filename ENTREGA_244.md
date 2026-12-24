# Entrega 244: API optativa y consulta privada

POST `/vehicles/creation` requiere Idempotency-Key y devuelve solo el comprobante original; GET `/vehicles/creation/{key}` consulta por cuenta y clave, con Cache-Control privado/no-store. Gerente/Superadmin, denegación final vigente y 404 privado para otra cuenta. Conserva sin cambios el POST `/vehicles` y las rutas anteriores. El comprobante no certifica el estado actual ni exige que el vehículo siga existiendo.
