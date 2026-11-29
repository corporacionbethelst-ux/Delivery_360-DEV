# Entrega 140 — detalle de gerencia y asignación comprobada

La pantalla de gerencia comparte ahora la lectura privada y presentación del
detalle operativo. Se mantienen el portal y permisos propios de cada rol. El
backend, endpoints y reglas de asignación permanecen sin cambios; no se añade
migración ni se reescriben registros.

## Precios y consultas independientes

Se retira la tabla que multiplicaba unit_price por quantity y elegía total_amount.
Productos y precio proceden de los componentes exactos y versionados existentes,
en USD. La ausencia de precio versionado continúa explícita; no se reconstruyen
importes históricos. Cotización BCV, cobros y devoluciones conservan sus módulos,
claves e identidad de orden, y se mantienen montados durante consultas y acciones
para preservar sus borradores mientras la cuenta y la orden sigan vigentes.

La orden se consulta independientemente del catálogo de repartidores. Un fallo
del catálogo no oculta el cliente, la ruta, el estado o el precio confirmado. Se
puede consultar de nuevo la lista activa. Se conservan coordenadas completas y
válidas, incluido 0,0, correo indicado y enlaces válidos de edición y seguimiento.
El detalle utiliza fechas de Caracas y la clasificación actual de estados; una
etapa sin asignación habilitada no se anuncia como una orden finalizada.

## Asignación manual y automática

La selección y la revisión central preceden al envío. Una guarda inmediata evita
doble confirmación. Antes de PATCH o POST se conserva un recordatorio por cuenta,
orden y pestaña; si el almacenamiento no permite verificarlo, la escritura no se
envía. No se ofrece seleccionar otra vez el mismo repartidor ya asignado.

La asignación manual acepta exclusivamente la confirmación canónica validada del
servidor, incluyendo orden, repartidor y entrega iniciada. Retira las reconstrucciones
optimistas, nombres inventados, temporizadores de refresco y mensajes efímeros de
éxito sin verificación. La automática consulta la orden después de su ACK: solo
cierra el recordatorio si el estado, repartidor y entrega consultados confirman el
resultado recibido. Si esa lectura falla o cambia el vínculo, conserva la revisión.
Los mensajes de éxito usan el aviso inferior derecho.

Ante una respuesta perdida o no verificable, no se repite la escritura. El marcador
sobrevive a recargar la pestaña y bloquea nuevas asignaciones desde esta pantalla.
Consultar asignación actual realiza GET y presenta el resultado actual, sin
atribuir automáticamente la última asignación al envío original. Después requiere
revisión y cierre local explícitos. Una desaparición o sustitución del marcador
durante GET mantiene el bloqueo. Un recordatorio ilegible se presenta para revisión
sin borrarlo automáticamente. No hay expiración que permita otro envío a ciegas.

Una denegación 401/403 de lectura o asignación retira el detalle y sus módulos
financieros. Un cambio de cuenta, rol, credenciales o ruta retira respuestas tardías;
un ACK de la cuenta anterior no puede poblar la nueva ni cerrar su recordatorio.
Los errores y confirmaciones se presentan en modales centrales.

## Límites conservados

El marcador es una protección local de sesión, no una clave de idempotencia del
backend ni deduplicación entre dispositivos. No se incorpora CAS de asignación.
El servidor conserva sus bloqueos, elegibilidad, documentos, auditoría y reglas.
Una consulta muestra el estado disponible en ese momento; no acredita presencia
física, cobro o autoría del último cambio. El cierre local no revierte ni reenvía
la orden ni sustituye la revisión del historial necesaria en un resultado incierto.

## Verificación

Las pruebas de contratos e interfaz cubren precios exactos, catálogo independiente,
roles, coordenadas, confirmación única, storage, ACK contradictorio o perdido,
recarga, cierre explícito, denegación, cambio de cuenta y sustitución del marcador.
Chromium sobre páginas de producción comprueba las escrituras sintéticas permitidas
(una manual y una automática), recuperación sin repetirlas, datos canónicos, error
de catálogo, modales y controles 320/390 px. Esos ACK son simulados explícitamente.

El laboratorio real amplía la lectura de gerencia: detalle, precio, referencias,
módulos financieros y controles móviles con API real. No añade escrituras de
negocio ni fixtures y compara 25 tablas protegidas originales. Se conservan las pruebas
backend de asignación real, los recorridos anteriores de moneda/cobros/devoluciones,
órdenes, perfiles, mapas y turnos, y los ensayos de lecturas y restauración.

Siguen pendientes aceptación del negocio, capacidad, infraestructura y homologación
de proveedores de PRODUCCION_PENDIENTES.md. No se declara producción 100%.
