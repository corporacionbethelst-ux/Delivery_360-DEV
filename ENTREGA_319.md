# Entrega 319: acceso operativo a asignación verificada

La ruta habitual de Operadores consultaba órdenes sin ofrecer un acceso al flujo
verificado de asignación de la 318. Ahora catálogo y detalle enlazan esa vista,
sin asignar directamente y sin incorporar módulos financieros de Gerencia.

## Cambios

- El catálogo /operator/orders conserva búsqueda/paginación del servidor y
  lectura de precios. Su columna de acciones permite abrir asignación o
  reasignación elegible, y revisar un envío pendiente con la identidad original
  de la orden. Las referencias contradictorias siguen en revisión.
- Se reutiliza el panel de recordatorios de asignación por cuenta y pestaña.
  Los avisos permanecen visibles aunque la orden no esté en el filtro o página.
  Cancelaciones pendientes muestran una advertencia sin exponer sus cuerpos;
  no habilitan una asignación nueva.
- El detalle del operador añade un panel violeta con acceso a gestión o revisión.
  Lecturas pendientes/fallidas no autorizan gestión desde datos obsoletos. Un
  401/403 retira el panel junto a la orden mediante el lector existente.
- La navegación de lectura y de asignación se liga al montaje y generación de
  credenciales. Se vuelve a comprobar el almacenamiento antes de abrir una
  asignación nueva; cambiar las credenciales no reutiliza una acción anterior.
- Abrir un envío pendiente permite revisar, no repetir una mutación. El flujo
  de destino conserva su GET, confirmación y comprobación de resultado, así
  como el retiro explícito del recordatorio.
- El catálogo mantiene seis columnas en escritorio y apila las acciones en
  móvil, con controles que ajustan el texto. Se conserva el diseño azul/violeta
  y el precio registrado, sin afirmar que el medio de pago acredita un cobro.

## Validación

Se añaden pruebas de acceso por rol, elegibilidad/reasignación, estado terminal,
recordatorios persistentes/mal formados, cancelación, filtros, lectura obsoleta,
denegación y cambios de credenciales/cuenta antes de navegar. Los lectores,
servicios y límites previos se conservan.

El navegador de Operadores mantiene su consulta de 2047 órdenes, corrección
acotada de página, errores, precios y comprobación de columnas. Se comprueban
también las nuevas acciones a 320/390 px. El ensayo compartido de asignación
añade una variante que entra desde catálogo y detalle del operador, y conserva
la entrada de Gerencia. Cada variante usa API sintética de loopback y permite
exactamente un PATCH manual con respuesta perdida y un POST automático seguido
de GET, sin reenvíos ni escrituras en datos del negocio. La confirmación se
comprueba a 320, 390 y 1440 px.

El cierre del PR registra resultados efectivos del CI sobre el SHA fuente,
publicación previa de la 318 y merge normal en main. No se modifican backend,
finanzas, cuotas, umbrales ni escenarios de carga: 50 repartidores, 900 segundos,
15 órdenes y p95 global por endpoint ≤ 1000 ms.

## Límites

La elegibilidad de navegación es orientativa. La vista de destino vuelve a
consultar y el servidor autoriza cada escritura. Los recordatorios no son
idempotencia de servidor, bloqueo entre dispositivos/pestañas ni prueba de
rechazo de una petición previa. La revisión no cancela una solicitud ya
iniciada ni atribuye el GET a un intento anterior.

Cloud volvió a fallar al arrancar por la consulta de capacidades del ejecutor.
No se afirman verificaciones locales nuevas, sincronización del checkout ni
hash independiente de ZIP. El código se conserva en GitHub y el historial local
y sus respaldos no se modifican. Preparación productiva: 23/35 (66%); quedan
aceptación humana, infraestructura definitiva y proveedores.
