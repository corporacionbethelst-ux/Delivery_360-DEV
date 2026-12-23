# Entrega 214: revisión por criterio y matriz de declaraciones

El centro muestra los cinco casos de cada criterio local por separado, con
conformes declarados, fallos, bloqueos, pendientes y observaciones incompletas.
Los filtros de incidencias y casos sin ejecutar facilitan revisar la ronda;
el JSON descargado conserva siempre sus 15 resultados, incluidos los ocultos.
Iniciar, retomar o preparar otra ronda restablece el filtro completo.

La herramienta `scripts/acceptance_matrix.py` consolida entre uno y veinte
informes validados para la misma revisión indicada independientemente. Rechaza
dos instantáneas de una misma ronda: no elige automáticamente la más reciente
ni permite duplicar resultados. Conserva el orden de origen y diferencia rondas
de cuentas distintas de varias rondas declaradas por una sola cuenta.

Un fallo prevalece sobre un bloqueo y ambos prevalecen sobre conformes. La
coincidencia de conformes e incidencias se señala como contradicción. Un caso
no ejecutado en otro informe mantiene cobertura parcial. Cada criterio queda
listo para revisión responsable solo si sus cinco casos se declararon conformes
en todos los informes. Esto no acredita identidad, dispositivos ni aceptación.

Las salidas JSON y Markdown se crean en un directorio privado nuevo; no se
sobrescriben archivos ni se copian las notas privadas a la matriz. Los originales
permanecen intactos. La aceptación y el avance siguen sin cambios automáticos.

El CI conjunto conserva todos los recorridos anteriores y añade archivos reales
retomados, filtros, exportaciones completas y una matriz con cuentas reales,
comparando las 28 tablas protegidas. Las entregas 213 y 214 se distinguen por sus
dos commits y documentación, y se integran juntas con el CI final aprobado.
