# Entrega 222: Archivos de evidencia acotados

Lectura de archivos regulares POSIX sin seguir enlaces, sin bloqueo en FIFO, máximo 2 MiB, UTF-8 y JSON con claves únicas y números finitos. SHA256 de los bytes leídos y salidas privadas 0600 nuevas sin sobrescritura.

Implementación: `scripts/report_io.py`.

El bloque se integra después de verificar la publicación 221 y aprobar el CI completo. No cambia dependencias, migraciones, permisos o escrituras de negocio del backend. Conserva pruebas y escenarios anteriores.

Los informes y comparaciones son revisiones locales de evidencia declarada. No acreditan autenticidad, aceptación humana, hardware definitivo, SLO productivo o RPO/RTO de producción. Los 13 criterios externos permanecen pendientes.
