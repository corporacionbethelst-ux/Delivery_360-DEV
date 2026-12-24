# Entrega 243: creación y comprobante atómicos

Bloqueo transaccional por actor/clave, resultado original inmutable y conflicto si cambia el contenido. El llamador confirma vehículo, auditoría y comprobante juntos. Revalida cuenta activa, rol y versión de sesión tras las esperas antes de confirmar; una denegación revierte todo. Repetir la clave original no recrea ni modifica un vehículo editado o eliminado. No reintenta solicitudes automáticamente.
