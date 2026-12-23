# Validación requerida de las entregas 215–220

Antes del desarrollo se cerró la publicación 214: ejecución51339250449,17trabajos,
dos ZIP descargados y cotejados, manifiesto/digests de ambos constructores, cachés
completas e inventarios publicados AMD64/ARM64 contra73 paquetes fijados. Prueba
privada conservada en scratch/entrega215-220/publication214-closed.json.

Se requieren pruebas unitarias de instalación, revisión de capacidad, tiempos de
recuperación, consistencia del panel, CSV y propietario vigente; suitefrontend
completa, tipos/lint/build y herramientas. Los ensayos de sockets loopback necesitan
permiso de red local; el error de sandbox no debe ocultarse ni motivar cambios
de aserciones. Todos los comandos y recorridos previos deben conservarse.

El navegador añade27checks y18 CSV en tres roles/tres anchos. El laboratorio
conserva36 escenarios y añade el CSV real, más validación del ensayo de50 cuentas
y las fases de restauración. La aceptación humana y producción siguen pendientes.

Antes de fusionar: CI de la fuente final aprobado,23 artefactos ligados a head/run
por bytes y SHA256, revisión de los JSON/capturas y comparación con las pruebas
anteriores; inventarios, observaciones nativas y SARIF. Bundle con historia, ZIP
fuente y parche verificados. Fusión normal con head esperado; main debe recibir
el árbol probado y quedar sincronizado sin cambios locales. Su publicación propia
se verifica por separado y se informa con su estado real.
