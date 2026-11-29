# Entrega 139 — órdenes privadas, navegación válida y fechas verificadas

La mejora abarca el detalle de órdenes del operador, el catálogo, navegación,
fechas y aceptación. Reutiliza los endpoints y permisos actuales y el precio
exacto; la actualización no requiere migraciones nuevas.

## Lectura privada y recuperación

El detalle valida la identidad de orden y la coherencia de repartidor y entrega
antes de mostrar enlaces. Normaliza campos canónicos y comprueba el vínculo
entrega/orden. Una respuesta tardía de otra sesión, cuenta, rol o ruta se descarta.
Ofrece Actualizar orden y Reintentar. Un fallo transitorio conserva la última
lectura señalada como tal; 401/403 retira los datos, incluido el precio. El error
inicial no se presenta como prueba de que la orden no exista. El mensaje técnico
no se imprime: el error aparece en un modal central con texto operativo seguro.

El catálogo también se desmonta por identidad, rol y credenciales. Conserva las
filas confirmadas ante un fallo transitorio y las retira ante una denegación.
Distingue ausencia de consulta de un resultado vacío confirmado y muestra el
error en modal central. Mantiene su lectura completa acotada y filtros locales.

## Navegación y estado operativo

Se retira el enlace a `/operator/riders/[id]`, una página que no existe. La tarjeta
muestra la identidad recibida y ofrece Consultar mapa operativo, identificado como
la vista general de posiciones informadas. No afirma abrir un perfil ni localizar
un repartidor en tiempo real. Ver entrega vinculada utiliza el ID recibido y el
vínculo con la orden comprobado; Volver al listado tiene destino explícito.

La clasificación usa los estados actuales ASIGNADO, EN_RECOLECCION, RECOLECTADO
y EN_RUTA. ENTREGADO, FALLIDO y CANCELADO se presentan como terminales. La clasificación visual no convierte estados no reconocidos en terminales;
la lectura conserva las validaciones del servicio. Un repartidor con ID pero sin perfil/nombre no aparece como
Sin asignar. La llamada al cliente solo se ofrece para un teléfono de formato
compatible con tel y longitud acotada.

## Fechas y presentación

Fechas sin zona se interpretan como UTC, de acuerdo con la respuesta del backend,
y se presentan en America/Caracas, también al cruzar medianoche. Fechas imposibles
se muestran ausentes. El catálogo aplica el mismo criterio. Las fechas de creación
y actualización se describen como registros de la orden, no como un historial
completo de eventos.

Cabecera azul/cian, tarjetas con acentos verdes, identidades con ajuste de línea
y controles adaptables conservan la estética profesional. El precio y artículos
versionados mantienen sus componentes y reglas; no se reconstruye USD desde
alias numéricos anteriores ni se acredita un cobro por el medio indicado.

## Verificación

Las pruebas nuevas cubren identidades contradictorias, roles, pérdida de acceso,
respuestas tardías, estado, fechas, enlaces válidos y precios preservados. Chromium
comprueba las páginas de producción, recuperación 503/403 y controles 320/390 px
con dispositivo Tokio. El laboratorio amplía la lectura real existente: consulta
orden y entrega como Operador, comprueba enlaces contra la API y la lectura móvil,
sin fixtures ni escrituras de negocio y con 25 tablas protegidas comparadas.
Se mantienen el recorrido real de precios exactos de ambos roles, turnos,
mapas, perfiles, cobros, retiros, referencia de lecturas y restauración.

Continúan aceptación del usuario, capacidad, infraestructura y proveedores externos
registrados en PRODUCCION_PENDIENTES.md; esta entrega no acredita producción 100%.
