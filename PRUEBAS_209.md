# Verificación de la entrega 209

- 52 contratos nuevos de serialización, descarga, identidad, aislamiento y
  ambas vistas; los 32 anteriores de consulta y 31 del formulario se conservan.
- Frontend esperado: 5.029 pruebas / 217 suites; herramientas: 497, tipos, lint y
  compilación de 52 páginas. Los resultados se comprueban en los registros y CI de
  la revisión final; una cifra esperada no acredita una ejecución aprobada.
- Navegador: 24 casos nuevos / 20 archivos exactos, total de 476 casos / 38 grupos;
  conserva los 452 anteriores, sin cambios en sus comandos o aserciones.
- API real: 32 escenarios conservando los 31 anteriores. El nuevo usa comprobantes
  existentes, cuatro descargas, ambas vistas y acceso denegado a otra cuenta.
  La descarga no añade solicitudes de creación ni escrituras; las 28 tablas
  protegidas se comparan antes/después. Recuperación de 53 tablas / 182 filas / 4 documentos.
- Inventarios AMD64/ARM64, seguridad, cierres nativos y 23 artefactos seleccionados
  deben corresponder a la revisión probada y verificarse por tamaño/SHA256.
- Revisar capturas actuales del formulario, consulta y descarga/error móvil;
  conservar logs de fallos y no cambiar aserciones para ocultarlos.

El primer build local no pudo descargar Inter por red restringida del sandbox;
la ejecución con red permitida conserva la configuración de fuentes. Las pruebas
de herramientas que requieren sockets locales se ejecutan con ese acceso.
La prueba nueva detectó un solapamiento de avisos con la descarga confirmada;
se corrige el espacio del diseño y se repite el clic normal, sin forzarlo.

Conservar bundle, ZIP fuente cotejado con Git, parche y sumas SHA256. Antes de
fusionar: publicación 208 cerrada, CI 209 aprobado, revisión/base vigentes y árbol
probado. Después: comprobar fusión normal, padres, árbol idéntico, 0/0 y copia limpia.
La publicación posterior de 209 se comprueba por separado; no es el CI del PR.
