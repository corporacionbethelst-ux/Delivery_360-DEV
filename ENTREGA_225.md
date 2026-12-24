# Entrega 225: Revisión de restauración

Exige imágenes API/web y hashes de ambas copias suministrados independientemente, comprobaciones de tablas/documentos/roles, ausencia de errores y cierre limpio. Valida UTC, fases monotónicas y objetivo local. Conserva la incertidumbre de redondeo al límite.

Implementación: `scripts/recovery_review.py`.

El bloque se integra después de verificar la publicación 221 y aprobar el CI completo. No cambia dependencias, migraciones, permisos o escrituras de negocio del backend. Conserva pruebas y escenarios anteriores.

Los informes y comparaciones son revisiones locales de evidencia declarada. No acreditan autenticidad, aceptación humana, hardware definitivo, SLO productivo o RPO/RTO de producción. Los 13 criterios externos permanecen pendientes.
