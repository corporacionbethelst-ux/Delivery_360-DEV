# Entrega 217: tiempos verificables del ensayo de recuperación

El reporte añade rehearsal_timing: reloj monotónico para preflight, restauración
con lecturas/navegador y cierre de recursos. El total incluye esas tres fases;
fechas UTC son metadatos separados. Sin objetivo explícito no se inventa cumplimiento.

El CLI restore admite --max-elapsed-seconds 1..86400. Es un objetivo local, no un
plazo que interrumpa una restauración: primero termina/verifica/cierra y conserva
result.json y --report; después devuelve error si excedió el objetivo. La comparación
usa el valor sin redondear. Un objetivo inválido se rechaza antes de mutaciones.

No mide el tiempo de detección de incidente, aprovisionamiento completo, creación
del backup o pérdida de datos. No acredita RPO ni RTO productivo. Conserva checks,
permisos, historia, aislamiento, apagado y volúmenes del procedimiento anterior.
CI verifica las fases además de restaurar realmente la copia. Avance22/35 (63%).
