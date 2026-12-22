# Verificación de la entrega 210

- 68 contratos nuevos: formato mínimo, archivos ajenos/alterados, tamaños,
  descarga y recursos, recordatorio exacto, selección/aplicación separadas,
  permisos, cambios de sesión y respuestas tardías. Se conservan los 32 de
  consulta y los 31 del formulario: 131 contratos dirigidos.
- Suite prevista: 5.097 pruebas frontend en 219 suites; tipos, lint y compilación
  de 52 páginas. Herramientas: 497, con sus contratos ampliados a 33 escenarios.
  Las cifras previstas se contrastan con los registros y CI de la fuente final.
- Navegador: 26 casos nuevos, ocho archivos mínimos, 12 GET explícitos y cero
  POST; conserva los 476 anteriores. Total previsto: 502 casos / 39 grupos.
- Laboratorio real: 33 escenarios conservando los 32 anteriores. El nuevo
  comprueba dos archivos exactos, contexto original cerrado, sesión nueva sin
  marcador, aplicación sin HTTP, GET explícito y rechazo local de otra cuenta.
  Las 28 tablas protegidas conservan sus hashes y no hay escrituras de negocio.
- Recuperación de 53 tablas, 182 filas y cuatro documentos; cuatro inventarios
  AMD64/ARM64, cierres nativos, 66 observaciones HTTP y SARIF sin hallazgos.
- Seleccionar 23 artefactos de la revisión correcta, cotejar tamaño/SHA256,
  revisar capturas actuales y conservar bundle, ZIP fuente, parche y sumas.

La primera ejecución dirigida detectó dos acciones que se volvían a vincular
al rotar credenciales. Se corrigió su vínculo a la sesión original, conservando
las aserciones; los 131 contratos posteriores pasaron. Los registros iniciales
se mantienen. La primera suite completa también registró una espera agotada en
una prueba anterior de auditoría de repartidores mientras había compilaciones y
navegadores simultáneos. Se conserva el resultado y se comprueba sin modificar
aserciones ni tiempos de espera; no se presenta ese intento como aprobado.
Los ensayos con API real solo se declaran aprobados tras su CI.

Antes de fusionar: publicación 209 cerrada, CI 210 completo, fuente/base vigentes,
árbol probado y evidencias. Después: fusión normal, árbol idéntico, ambos padres,
sincronización 0/0 y copia limpia. La publicación posterior de main210 es una
comprobación distinta del CI del PR.
