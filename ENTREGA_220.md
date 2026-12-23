# Entrega 220: validación integrada de operación y preparación

Añade27 comprobaciones de navegador en320/390/1280 para Superadmin, Gerente y
Operador: exportación completa, cambio de período con snapshot anterior retirado,
rechazo de cohortes contradictorias, modal central recuperable y geometría.
18 CSV y18 capturas previstos. Conserva los584 checks anteriores para611 en 43 grupos.

Nuevo recorrido de API real para los tres roles: seisCSV comparados con las
respuestas realmente mostradas, cero consultas de dashboard adicionales por
descarga, seis capturas móviles y28 tablas protegidas idénticas. El resumen pasa
de 36 a 37 escenarios conservando todos los anteriores y sus aserciones; el trabajo
dispone de68 minutos para incluir la espera de cuota del recorrido nuevo.

Integra la revisión de los objetivos locales120 s / 2000 ms sobre el ensayo existente
con imagen esperada observada independientemente, y verifica las fases reales
de restauración. No convierte ejemplos locales en acuerdos SLO/RPO/RTO.

La integración exige CI completo de la revisión final,23 artefactos cotejados,
inventarios/capturas y respaldos conservados. Ver PRUEBAS_215_220.md y AVANCE_220.md.

## Corrección de dependencia detectada por el CI

El primer CI del bloque detectó GHSA-26pv-57r2-4g6r en Axios1.21.0, ya presente
en main. Se fija Axios 1.23.0 y su lock; se retira proxy-from-env, que Axios ya no requiere.
Las versiones de los demás paquetes y los metadatos opcionales ajenos se conservan. La auditoría de nivelmoderado permanece activa. El commit correctivo
se conserva separado dentro de220, sin reescribir los seis commits anteriores.
La revisión final debe aprobar todos los controles con esa versión instalada.
