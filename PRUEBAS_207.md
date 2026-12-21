# Verificación de la entrega 207

- Cuarenta contratos nuevos: formato exacto, identidad esperada, fechas, campos
  adicionales, resultados alterados, exclusión de archivos de recuperación,
  reserva de recursos, retirada/revocación incluso ante fallo y sesión/roles.
- Tipos, lint y compilación de producción; suite completa del frontend.
- Dieciocho recorridos sintéticos a 320/390 px: confirmación directa,
  recuperación por consulta, búsqueda independiente, 404, 403, actor/clave
  contradictorios y fallo de descarga. Seis archivos cotejados íntegramente;
  diez POST de las operaciones de prueba y dieciséis GET explícitos, sin HTTP
  adicional al descargar y sin claves, tokens o reenvíos añadidos.
- Conservación de los 18 recorridos de reenvío con misma clave de la 206 y de
  todos los comandos/archivos anteriores de frontend. CI ejecuta 434
  comprobaciones sintéticas en 36 grupos si todos los anteriores se conservan.
- Nuevo escenario funcional real, además de los 29 anteriores: exige un
  comprobante de fixture ya persistido, repite una sola vez su POST por API,
  compara la respuesta exacta y las tablas protegidas antes/después, descarga
  dos copias desde la UI y comprueba que otra cuenta no puede leerlas.
- Resumen CI ampliado a 30 escenarios: omisiones y fallos siguen diferenciados;
  sus contratos cotejan identificadores y resultados con el workflow real.
- Recuperación aislada previa conservada: 53 tablas, 182 filas y cuatro
  documentos en el laboratorio completo. El nuevo ensayo no añade filas.

Los ensayos sintéticos interceptan la API y no son operaciones reales. El nuevo
ensayo nativo verifica un replay por API de una eliminación ya confirmada; no
repite eliminaciones nuevas ni prueba coordinación entre claves diferentes.
Una copia JSON local puede editarse y no autentica por sí sola al servidor.

La primera suite local tuvo un timeout de cinco segundos en un ensayo anterior
de auditoría mientras las compilaciones Docker agotaban el disco. Ese ensayo
pasó sin cambios al aislarlo. Las compilaciones simultáneas del laboratorio local
se detuvieron por espacio; sus logs se conservan y la validación nativa completa
es obligatoria en CI. No se aumentaron tiempos ni se retiraron aserciones.

Los resultados finales por revisión, artefactos y hashes se adjuntan al PR antes
de su integración; ningún resultado pendiente se presenta como aprobado.
