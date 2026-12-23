# Verificación conjunta 213 y214

Se conservan todos los contratos y comandos anteriores. El resumen del
laboratorio amplía sus contadores de35 a 36 escenarios sin retirar aserciones.
El tiempo máximo del laboratorio pasa de 60 a 64 minutos para el ensayo adicional
de cuentas reales, que respeta la ventana de peticiones de61 segundos.

Las comprobaciones nuevas cubren lectura/revisión/reanudación, identidad original,
sesiones y respuestas tardías, JSONv1 estricto, filtros y exportación completa.
La matriz cubre fallos frente a conformes, bloqueos, cobertura parcial, rondas
duplicadas, límites, revisión incorrecta, originales intactos y salidas privadas.

El navegador añade26 casos en 320/390/1280 con14 JSON completos; conserva558 anteriores
para 584 en 42 grupos. El nuevo recorrido nativo retoma los dos informes incompletos
del ensayo previo, conserva contexto/notas/15casos y crea la matriz. No se
modifican archivos originales ni28 tablas protegidas. La restauración anterior
de 53 tablas, 182 filas y 4 documentos debe mantenerse.

Antes de fusionar se exige el CI completo de la revisión final,23 artefactos
cotejados por tamaño/SHA256/revisión/ejecución, inventarios AMD64/ARM64, registros,
capturas actuales y SARIF. Deben conservarse bundle, ZIP fuente, parche y sumas;
la fusión normal debe dejar el mismo árbol probado y un checkout limpio 0/0.

El CI no sustituye aceptación humana, infraestructura definitiva o proveedores.
