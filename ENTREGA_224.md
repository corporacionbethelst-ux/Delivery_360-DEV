# Entrega 224: Comparación de capacidad local

Compara informes completos de 50 repartidores con la misma mezcla, duración y cadencia. Recalcula p95 máximo por ronda/endpoint, variación y límite local explícito. Una línea base cero produce porcentaje indefinido si el candidato aumenta.

Implementación: `scripts/capacity_compare.py`.

El bloque se integra después de verificar la publicación 221 y aprobar el CI completo. No cambia dependencias, migraciones, permisos o escrituras de negocio del backend. Conserva pruebas y escenarios anteriores.

Los informes y comparaciones son revisiones locales de evidencia declarada. No acreditan autenticidad, aceptación humana, hardware definitivo, SLO productivo o RPO/RTO de producción. Los 13 criterios externos permanecen pendientes.
