# Entrega 246: cliente tipado y clave conservada antes del envío

Valida actor/clave, identidad, fecha y todos los campos originales. El cliente nuevo usa exclusivamente las rutas optativas. El recordatorio por cuenta/pestaña guarda solo la clave antes de enviar, verifica su escritura y no sobrescribe estados corruptos o existentes. Retira únicamente el intento cuyo comprobante coincide; no almacena placa/notas ni convierte un 404 en permiso de registrar otra clave.
