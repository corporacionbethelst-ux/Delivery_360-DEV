# Revisar evidencias locales desde Delivery360

Acceso: Gerente/Superadmin → **Revisión de evidencias** (`/manager/admin/review`).
La ronda existente continúa en **Aceptación local**. Esta pantalla no envía los
archivos al servidor, no modifica órdenes/pagos ni acredita aceptación. Usa solo
archivos compartidos expresamente contigo; conserva los originales.

## Consolidar rondas

1. Registra y descarga las rondas desde Aceptación local, con el SHA completo de
   la misma versión probada. En cada equipo/rol usa perfiles de navegador separados.
2. En Revisión de evidencias indica ese SHA y selecciona juntos de 1 a 20 JSON de
   hasta 64 KiB por archivo. Los JSON de resumen/matriz no sustituyen rondas originales.
3. Revisa el total y aplica explícitamente. Un archivo inválido rechaza toda la
   selección. Dos exportaciones de la misma ronda se rechazan aunque difieran sus
   resultados; selecciona expresamente una, conservando ambas fuera de la aplicación.
4. Revisa incidencias, cobertura incompleta y contradicciones. Expande cada caso
   para identificar su informe de origen y consulta su procedencia declarada.
5. Descarga JSON/CSV para la revisión responsable. Incluyen todos los 15 casos aun
   si filtras; omiten notas, cuentas y metadatos del equipo. Este resumen tiene un
   formato distinto del informe original de ronda y de la matriz Python.

Un fallo prevalece sobre bloqueo/conforme; un bloqueo sobre conforme. Si un equipo
no ejecutó el caso, otro conforme no completa su cobertura. Una misma cuenta puede
aportar varias rondas distintas y sigue contando como una cuenta declarada.

## Comparar resúmenes operativos

Descarga los JSON desde el panel. Selecciona primero el base y luego el posterior;
ambos requieren el mismo inicio y calendario. El fin y la fecha de consulta del
posterior deben ser iguales o posteriores. Se pueden comparar dos cortes de Hoy
antes de cambiar de día. Al avanzar el inicio de una ventana móvil, corresponde
iniciar otra comparación. No se equiparan calendarios diferentes.

La pantalla separa cohortes del período y estado observado en cada consulta.
Diferencia = posterior − base; no prueba causalidad, operaciones nuevas o mejora.
Cuando se amplía el corte, el total incluye más tiempo y posibles correcciones.
Los días ausentes en uno de los archivos quedan sin dato, sin presumir cero.
SLA usa puntos porcentuales; las métricas desconocidas conservan nulo. El CSV usa
celda vacía para ese desconocido y conserva ambos fines de período en cada fila.
Las descargas incluyen métricas y todos los días, aunque estén en una sección cerrada.

## Sesión y límites

Los archivos solo viven en memoria. Salir o cambiar credenciales/cuenta retira la
revisión; una lectura tardía no puede reponerla. Retirar datos usa confirmación
central y conserva originales. Errores privados centrales; avisos abajo a la derecha.
La lectura tiene límite de cinco segundos. JSON duplicado, no finito, incompleto o
con campos añadidos se rechaza. No hay subida, persistencia automática ni firma.
La revisión CLI también conserva sus formatos anteriores y sus salidas nuevas0600.
