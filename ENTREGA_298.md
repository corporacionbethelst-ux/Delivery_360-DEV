# Entrega 298: referencia de capacidad medible

Se incorpora la referencia indicada por el usuario: cincuenta repartidores y p95
máximo de un segundo. La duración de quince minutos continuos también fue confirmada por el usuario;
la procedencia queda explícita. El centro de aceptación muestra la referencia en una
tarjeta adaptable azul/índigo, preservando los quince casos, informes y navegación.

Nuevo ensayo continuo de GPS y lecturas propias con renovación real de sesiones,
sin ampliar caducidades ni cuotas. Conserva cada muestra en archivos acotados y
privados; la revisión independiente exige imágenes/revisión esperadas, hashes,
identidades distintas, duración, cadencia y conservación de datos/documentos.
Recalcula p95 completo por operación y muestra también el peor p95 por ronda.

El CI añade una medición separada y obligatoria, en paralelo con el laboratorio
funcional anterior. Una medición válida puede incumplir la referencia y lo declara;
no significa aceptación productiva. El modo de revisión estricto permite exigir la
referencia sin borrar evidencia. Todos los trabajos anteriores siguen obligatorios.
Permisos, reglas de dinero, OTP, dependencias y migraciones conservados. El único
ajuste del backend limita relaciones no usadas en la lectura inicial de GPS.

Publicación297 verificada previamente con17trabajos, ZIP/digests, cachés e
inventarios AMD64/ARM64. Los commits originales y publicados se respaldan antes de
integrar; el CI de la nueva fuente y sus artefactos se revisan primero.

Ver CAPACIDAD_REFERENCIA_298.md y AVANCE_298.md. Persisten22/35criterios(63%): faltan
mezcla representativa con operación/workers, aprobación responsable y entorno real;
no se certifica R3/R4 automáticamente por aprobar una medición del laboratorio.

El ejecutor prepara únicamente el directorio `uploads/documents` si falta en un
laboratorio recién creado, tras comprobar entorno y marcador de base de datos.
La preparación ocurre antes de las huellas de conservación; no adopta vínculos ni
archivos, conserva el directorio y todos sus contenidos existentes y deja el volumen
preparado al finalizar. No modifica datos de producción ni reduce las guardas.

La medición inicial conservada mostró p95 GPS de1.001,84ms (p95 global918,804ms).
Se retira la carga automática innecesaria del vehículo asignado en la consulta
inicial de heartbeat. Sus permisos, bloqueo y validación de documentos, coordenadas,
contrato HTTP, asignación y saldos permanecen iguales. Cuatro regresiones con SQL
real verifican la ausencia de consultas de vehículos tanto asignados como ausentes,
en estados ACTIVO/OCUPADO. La comparación final requiere repetir todo el ensayo.
