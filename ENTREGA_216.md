# Entrega 216: revisión de objetivos locales de capacidad

Revisa offline el informe existente de50 repartidores contra una imagen esperada
independiente y objetivos explícitos de duración y p95. Recalcula percentiles
por endpoint y ronda desde150muestras únicas, verifica cadencia, HTTP, limpieza
y conservación declarada de datos/documentos. Un promedio global no tapa una
ronda lenta. El objetivo incumplido conserva informe y salida de error.

CLI: python scripts/capacity_review.py informe.json --expected-image sha256:...
--minimum-duration-seconds 120 --maximum-p95-ms 2000 --output revision-nueva.json

Los valores del CI son objetivos del laboratorio, no SLO del negocio. Máximo
2 MiB de entrada, claves duplicadas rechazadas, salida0600 sin sobrescritura ni
red. Los informes son declaraciones: no autentica procedencia ni hardware.
No mide workers, login, producción o mezcla sostenida real. R3/R4 siguen
pendientes; avance22/35 (63%). CI conserva el ensayo previo y añade su revisión.
