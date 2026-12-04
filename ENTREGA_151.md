# Entrega 151 — Selectores nativos y prioridad de los modales

Los campos de inicio y fin de turnos usan una presentación de bloque para conservar visible y accesible el selector nativo de fecha y hora a 320 píxeles. El control anterior heredaba una presentación flexible que desplazaba el botón nativo fuera del área de contenido. Se conservan la tipografía, el espaciado, el tipo datetime-local y toda la programación, conversión UTC/Caracas y validación de horarios existentes.

Los avisos informativos conservan su posición inferior derecha y pasan a una capa situada debajo de los modales generales. Esto permite priorizar errores y confirmaciones sin elevar los modales por encima de los menús desplegables ni alterar sus portales. Los mapas existentes ya contienen sus capas internas. La protección específica del modal OTP de la entrega anterior se conserva.

La regresión de navegador mide el editor y el botón auténticos de Chromium dentro del árbol de controles nativos, comprueba sus segmentos editables y el punto de acceso al calendario. Revisa valores vacíos y completos a 320 y 390 píxeles. El recorrido sintético se ejecuta con configuraciones de idioma en-US y es-VE y dispositivo en Tokio, conservando la petición exacta de horarios de Venezuela. El recorrido con API real conserva sus nueve comprobaciones, las cuatro operaciones anteriores y las tablas originales protegidas; incorpora la misma medición nativa sin enviar otra programación.

La prueba de producción conserva sus catorce comprobaciones y añade confirmaciones mientras hay un aviso de exportación activo, con cancelación sin mutaciones y capturas móviles. Se mantienen el cierre con OTP, catálogos, creación de órdenes, comprobantes y restauración existentes.

No cambia backend, API, modelos, dependencias, migraciones ni reglas monetarias. La integración exige CI completo de la fuente final, artefactos vinculados al commit y revisión de capturas. Publicación de código; las pruebas continúan en local y la capacidad de producción requiere validación independiente.
