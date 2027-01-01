# Fase 10: lecturas de órdenes y exportaciones retirables

Base: fase 9 PR #503, main 661e18baca6699ca830191a06fce7017bcf5ee6b.
Su CI y publicación se verifican antes de integrar este bloque.
El cierre del PR registra resultados reales, artefactos, fuente y merge.

## Alcance

Las páginas de órdenes de Gerencia, Operador y Repartidor descartaban respuestas
obsoletas, pero no cancelaban el transporte al retirar una lectura. Ahora pasan
la señal exacta hasta la API y comparten la frontera de sesión y el plazo total
de 30 segundos ya utilizado en los catálogos de flota. El plazo de una consulta
incluye la lectura correctiva de paginación cuando corresponde.

Cambiar de credenciales, salir de la página o sustituir una consulta aborta su
solicitud pendiente. Los validadores comprueban también la señal antes/después
del HTTP: un transporte que ignore la cancelación no puede publicar datos.
La cancelación libera únicamente su propia operación; una respuesta antigua
o su finally no liberan una lectura o exportación posterior.

En las tres pantallas hay un control adaptable con «Cancelar consulta».
Retirar una lectura no representa un catálogo vacío ni confirma los datos:
se conserva la última página confirmada, si existe, y se exige una consulta
explícita para habilitar sus acciones. No se repite la lectura automáticamente.
Los errores y el plazo agotado usan el modal central existente; los avisos de
cancelación aparecen abajo a la derecha.

## Exportación

La consulta completa sigue usando una sola lectura del servidor y su límite
de 1.000 órdenes. La página exportada conserva el alcance de su instantánea.
Cancelar una exportación no invalida la consulta previamente confirmada,
no descarga un resultado tardío y permite solicitarla de nuevo explícitamente.

La exportación CSV admite una comprobación opcional de vigencia antes de leer
celdas, tras serializar y justo antes del clic. Se comprueban cuenta, generación,
selección y lease vigentes. Se retiran enlace y URL cuando el clic queda impedido.
Los consumidores anteriores sin comprobación mantienen su API y formato.
Ni retirar una lectura ni agotar su plazo cancelan un cambio de negocio enviado.

## Validación

Pruebas dirigidas de señales preabortadas, transporte que ignora abort,
sustitución de lecturas, retirada de sesión/montaje, plazo total con paginación
correctiva y callbacks antiguos durante una nueva exportación. Pruebas CSV de
retirada antes de celdas, durante serialización y antes del clic real.

Los tres recorridos de navegador existentes agregan cancelación en 320/390 px,
plazo total de 30 segundos con modal central, salida de la página y recuperación
explícita. Gerencia añade cancelación de exportación sin descarga. Usan la
compilación real con API simulada y solicitudes retenidas; no se presentan
como capacidad productiva. Exigen 6/5/5 controles y tres capturas por pantalla,
además de todos sus controles anteriores.

Permanecen los cincuenta escenarios nativos, las guías/evidencias de aceptación,
los perfiles SDK y los ensayos de cincuenta repartidores/900 s, quince órdenes
y treinta tareas SLA en el combinado. p95 global por endpoint <= 1000 ms.
No se amplían timeouts del workflow ni se reducen cuotas, escenarios o umbrales.

## Avance y dependencias

Preparación verificada: 23/35 (66%), doce criterios pendientes. El código no
concede aceptación humana ni acredita hardware, TLS, restauración o proveedores.
Tres aceptaciones locales y nueve dependencias de entorno/proveedores siguen
pendientes. No hay servidor/dominio; RPO/RTO y canales/SMTP requieren decisión.

Se conservan base USD, conversión VES/BCV, cobros manuales y devoluciones a moneda
y tasa originales. No se alteran órdenes, pagos, OTP, asignaciones ni permisos.
Cloud sigue sin ejecución disponible: checkout, stash, respaldos, imágenes,
volúmenes y contenedores locales intactos; sincronización pendiente.
