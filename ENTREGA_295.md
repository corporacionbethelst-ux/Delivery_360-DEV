# Entrega 295: encabezados operativos legibles y acciones accesibles

La corrección local de flota se extiende al componente OperationsHeader compartido.
El texto recibe una base de ancho preferida y las acciones pasan a otra fila si no
caben. El grupo de acciones tiene un ancho máximo y nombre accesible; los títulos
y descripciones admiten palabras largas. Se conservan los colores, controles,
roles, eventos, rutas y los ajustes locales de la 294.

Una prueba de navegador añade contenido limitado a 600 px en escritorio y conserva
móvil de 320 px, tres roles, tres gestiones y las 96 comprobaciones originales de
cancelación, plazo, sesión, ancho de título y ausencia de solapamiento. El ajuste
solo modifica el contenedor de la prueba: no cambia la ventana ni retira controles.
El mismo caso contra la versión anterior redujo el título a 82 px y falló el
mínimo de 120 px. El candidato superó los 96 casos, su build y las 5752 pruebas
en 260 suites; el CI de la revisión publicada sigue siendo obligatorio.
Se esperan 1206 comprobaciones de producción en 55 grupos, conservando las 1110
anteriores. Los resultados efectivos y capturas se verifican en el PR; la matriz
de 47 escenarios reales y todos los pasos anteriores de CI permanecen obligatorios.

El recorrido anterior de cambios administrativos cierra explícitamente el aviso
informativo del comprobante con su botón antes de operar sobre el contenido que
queda debajo. Mantiene las 42 comprobaciones, modales y confirmaciones originales;
no fuerza clics ni oculta notificaciones. Se conservan los registros del intento
fallido y solo el CI completo de la revisión corregida cuenta para integrar.

Sin cambios en API, backend, modelos, migraciones, dependencias o escrituras.
La publicación 294 debe cerrarse independientemente antes de aplicar este candidato.
La publicación de imágenes propia se verifica por separado tras integrar.

Preparación productiva: 22/35 (63%), con 13 cierres externos pendientes. La mejora
de interfaz no sustituye aceptación humana ni pruebas en infraestructura definitiva.
