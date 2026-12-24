# Entrega 228: Actualización con invalidación inmediata

Actualizar invalida sincrónicamente los callbacks de descarga antes del siguiente render. El ciclo de consulta incorpora una revisión; oculta el dato anterior, agrupa actualizaciones simultáneas y solo expone la respuesta vigente.

Implementación: `frontend/src/hooks/useOperationalDashboard.ts`.

El bloque se integra después de verificar la publicación 221 y aprobar el CI completo. No cambia dependencias, migraciones, permisos o escrituras de negocio del backend. Conserva pruebas y escenarios anteriores.

Los informes y comparaciones son revisiones locales de evidencia declarada. No acreditan autenticidad, aceptación humana, hardware definitivo, SLO productivo o RPO/RTO de producción. Los 13 criterios externos permanecen pendientes.
