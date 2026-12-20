# Entrega 199 — concurrencia de metadatos de zonas

La ficha y el catálogo usan operaciones condicionales para evitar sobrescribir o eliminar una versión operativa distinta de la revisada. GET /zones/{id}/metadata devuelve ID, nueve campos operativos y metadata_revision, con ETag fuerte de esa representación. PATCH y DELETE /metadata requieren If-Match (64 caracteres hexadecimales minúsculos, sin comillas o con comillas fuertes). Ausencia: 428; formato inválido: 422; estado diferente: 409 con código ZONE_METADATA_CONFLICT.

El servidor bloquea la fila, vuelve a verificar cuenta/rol/versión de sesión y compara la revisión antes de escribir o desasignar repartidores. El acuse de PATCH se congela dentro del bloqueo; DELETE confirma la revisión retirada. La revisión no depende de precios, factores, estadísticas ni updated_at. No cambia esquema ni dependencias.

Un conflicto tipado obliga a consultar una ficha válida y descarta el borrador. Solo una nueva acción expresa inicia otra operación. Un 409 desconocido, fallo de red o acuse inválido conserva la barrera de incertidumbre de la 198 incluso después de consultar. Servidores incompatibles no provocan un reenvío por endpoints antiguos. Se conservan modales centrales, avisos inferiores derechos, paneles y colores.

La revisión es de contenido: no detecta cambios que vuelven exactamente al estado anterior. No sustituye idempotencia persistente entre pestañas/sesiones. Los endpoints antiguos siguen disponibles por compatibilidad; actualizar todos los clientes es necesario para aplicar el protocolo condicional a sus operaciones.

Validación: contratos HTTP aislados, permisos, límites y acuses; carreras PostgreSQL con dos escritores y eliminación concurrente, revocación durante espera real de bloqueo; contratos de frontend y regresiones de navegador existentes. Los resultados finales quedan vinculados al PR y al CI del commit integrado. No se certifica producción ni se cierra evidencia externa pendiente. Véase AVANCE_199.md.
