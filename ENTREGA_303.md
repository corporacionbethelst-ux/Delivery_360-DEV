# Entrega 303: plan de capacidad y aceptación responsable

La publicación de la 302 se verificó en main `c4cd3bde6ef73b25f05753b2bbcb32a819cb7d3a`, pipeline 52063355219: 19 trabajos aprobados, hashes de ambos artefactos de publicación, digests de los constructores, exportación de cachés e inventarios AMD64/ARM64 conforme a los locks. La copia temporal fallida de Docker se retiró comparando antes y después los inventarios existentes, que quedaron idénticos. El cambio local anterior se conservó en un stash y en una copia adicional antes de alinear el directorio original con main.

La guía `/manager/admin/acceptance` muestra la mezcla acordada además de la referencia independiente de lecturas. Identifica 50 repartidores, 15 minutos, 15 órdenes completas a razón de una por minuto y 30 tareas SLA en un worker real. Explica el alcance del p95, las muestras iniciales y la antigüedad SLA sintética del laboratorio.

Un modal central permite descargar un plan Markdown estático para operación, administración e infraestructura. El plan diferencia planificación de evidencia, omite cuentas y observaciones y mantiene pendiente repetir la carga en el servidor definitivo. La descarga no ejecuta tareas, no cambia declaraciones ni acredita aceptación. Los fallos de descarga usan un modal central y los avisos informativos conservan su posición inferior derecha. Los portales se retiran al finalizar la sesión.

El controlador de carga valida ahora toda la definición del perfil acordado: identidad, esquema, tipos, cadencias, alcance, cola, concurrencia, reloj sintético y objetivo de latencia. Un booleano o flotante no sustituye un entero; una referencia de lecturas incompatible impide ejecutar o revisar como si fuese la mezcla aprobada. Se conservan las cargas, cuotas, tiempos y muestras anteriores; no se modifica el JSON del acuerdo ni el código de negocio del backend.

Las pruebas de navegador conservan los controles anteriores y añaden el plan de capacidad en Gerente/Superadmin a 320 y 1280 píxeles, con descarga real, modal, ausencia de desbordamiento y declaraciones intactas. Los resultados de laboratorio y la aceptación humana permanecen separados.

La preparación productiva permanece en **23/35 (66%)**, con **12 criterios pendientes**. Esta entrega facilita su ejecución y revisión; no sustituye la aceptación de los tres responsables, el servidor definitivo ni la homologación de proveedores.
