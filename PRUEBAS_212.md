# Verificación de la entrega 212

Las pruebas nuevas cubren los 13 déficits del catálogo, quince resultados
iniciales, estados inválidos, notas requeridas, metadatos acotados, fechas UTC,
revisión esperada, declaraciones completas sin certificación y archivos privados.
Se verifican roles, contexto bloqueado, sesión, descarga fallida, retiro confirmado
del borrador y conservación al cancelar. No se modifican pruebas anteriores,
salvo los contadores del resumen que incorpora un escenario funcional nuevo.

El navegador añade 26 casos en 320/390/1280 px con Gerente/Superadmin y 14 informes
reales descargados que valida Python. Cubre resultados parciales, quince conformes
declarados, fallo sin nota, corrección, nueva ronda, cambio de credenciales y error
de descarga. Mantiene las 532 comprobaciones anteriores. Los resultados declarados
no elevan el porcentaje, y se exige cero escrituras de negocio.

El laboratorio añade el escenario 35 con cuentas locales reales: exporta dos
declaraciones incompletas ligadas a la revisión del CI. Compara los hashes de todas
las tablas operativas protegidas y audit_logs; ninguna cambia por usar el centro.
Conserva los otros 34 escenarios y la restauración aislada.

Antes de fusionar se requiere frontend, tipos, lint, compilación, backend,
herramientas, seguridad, contenedores e inventarios AMD64/ARM64 aprobados.
Se cotejan artefactos con SHA/tamaño/revisión/ejecución, registros, capturas,
cierres nativos y SARIF; se guardan bundle, fuente, parche y sumas. La fusión
normal debe conservar el árbol probado y dejar el checkout sincronizado con main.
La publicación propia de main212 se distingue del CI aprobado del PR.

La aceptación humana sigue la guía ACEPTACION_LOCAL.md; el CI no la sustituye.
