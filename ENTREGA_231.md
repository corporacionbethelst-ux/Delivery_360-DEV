# Entrega 231: archivos de aceptación privados y acotados

La revisión offline adopta el lector de archivos regulares sin seguir enlaces ni bloquearse en FIFO. Mantiene el límite de 64 KiB y rechaza UTF-8 inválido, claves duplicadas y números no finitos. Los resultados nacen con permisos 0600, sin una ventana previa de permisos abiertos ni sobrescritura. Conserva formatos y reglas de aceptación anteriores.
