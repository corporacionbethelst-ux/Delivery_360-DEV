# Entrega 162 — Instantes UTC explícitos en seguimiento GPS

La ingesta GPS, los mensajes WebSocket locales y Redis, la posición actual por
orden, el historial y la hidratación de posiciones publican horas con zona UTC
explícita. Reutilizan el serializador común y conservan microsegundos, coordenadas
cero y fechas ausentes. Un instante de las 01:02 UTC equivale a las 21:02 del día
anterior en Caracas; la respuesta deja de depender de la zona del consumidor.

La interfaz existente ya normaliza las fechas antiguas sin zona; conserva esa
compatibilidad. No cambia el diseño, el reloj guardado UTC sin zona, el orden de
los recorridos, los permisos por propietario ni el cálculo de frescura o ETA.
Tampoco modifica saldos, bonos, pagos, esquema, dependencias o infraestructura.

Nueve contratos nuevos verifican Redis, hidratación y lecturas HTTP reales sobre
SQLite aislado; comprueban el instante en Caracas, datos ausentes y snapshots sin
escrituras. El recorrido WebSocket montado comprueba el mismo instante para UTC
sin zona y desplazamientos -04:00 y +03:00 en ambos canales y la respuesta HTTP.
Las pruebas existentes mantienen el aislamiento de roles y suscripciones.

Continúan pendientes la aceptación operativa del usuario, capacidad con volumen
y hardware representativos, homologación de proveedores e infraestructura.
