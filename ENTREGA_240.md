# Entrega 240: recorridos completos y comparación de cortes crecientes

Amplía la comparación a cortes crecientes con el mismo inicio/calendario, mostrando
ambos intervalos y sin inventar cero para días ausentes. Añade navegador de producción
y con sesiones/API reales, exportaciones completas, rechazo de lotes/contextos,
credenciales retiradas y conservación de las tablas originales. Los escenarios y
comandos anteriores se conservan. Guía de usuario y avance con 13 criterios externos
pendientes. La integración exige CI completo y publicación 230 verificada.

El navegador detectó y corrigió la retirada pasiva de credenciales: se observa storage, foco y retorno visible para invalidar la revisión sin esperar otra acción. Regresión de pantalla con storage/foco y guards de lecturas tardías.
