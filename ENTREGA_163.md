# Entrega 163 — Calidad de GPS y validación antes de guardar

Las cuatro entradas de posición —ubicación y heartbeat de repartidores,
telemetría y tracking— comprueban coordenadas dentro de sus límites geográficos.
Las mediciones declaradas de precisión, velocidad, batería y rumbo conservan
sus límites y rechazan valores no finitos en los contratos que las admiten.
La ruta antigua incorpora las restricciones compartidas de sus campos existentes.
Los errores HTTP de validación mantienen el formato y el estado 422 de la API.

`POST /tracking/update-location` ahora conserva la precisión opcional recibida.
Antes el modelo descartaba ese campo y se guardaba como ausente. El servicio
valida también las llamadas internas antes de ejecutar SQL o publicar posiciones.
Conserva cero, ausencia, microsegundos, coordenadas extremas válidas y las unidades
originales: velocidad de tracking en km/h y del heartbeat en m/s. No convierte
ni rellena mediciones desconocidas. Las rutas antiguas mantienen el almacenamiento
operativo anterior; validar sus metadatos no añade historial ni telemetría persistida.

Los dos heartbeats publican su instante guardado con UTC explícito. Las horas
se convierten correctamente al día anterior en Caracas cuando corresponde.
El frontend comprueba coordenadas y metadatos antes del HTTP y conserva las
coordenadas originales aunque un objeto sin tipos incluya claves de posición.
Mantiene un solo envío y propaga fallos sin reenviar automáticamente.

Los contratos HTTP usan SQLite aislado, identidades controladas y la lógica
real de propiedad y actividad. Comprueban el rechazo antes de las consultas
operativas para coordenadas inválidas,
precisión persistida y frames Redis coincidentes, bloqueo por propietario y
suspensión, y el instante conservado. Un delta explícito de tres modelos GPS
permite conservar íntegros los contratos históricos de rutas, permisos y OpenAPI.
Los casos del frontend verifican los límites, ceros, unidades y fallos de red.

No cambia diseño, saldos, bonos, pagos, devoluciones, modelos de base de datos,
migraciones, dependencias, workflow ni infraestructura. Continúan la aceptación
operativa, la capacidad representativa y la homologación de proveedores reales.
