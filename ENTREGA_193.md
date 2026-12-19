# Entrega 193 — baja de vehículos y recuperación sin repetir comandos

La entrega 192 debe quedar verificada primero: main
`6d018f50db83b8541f1871cec683a707017942df`, CI50427468426, publicación por
digest, inventarios AMD64/ARM64 y exportaciones reales de caché. La preparación
local de esta entrega no certifica por sí misma esos resultados.

El catálogo de vehículos conserva su estructura, búsqueda, filtros y revisiones.
La baja usa ahora un diálogo propio con identificación del vehículo, consecuencias,
confirmación y consulta del estado observado. El contenido largo puede desplazarse;
las acciones permanecen visibles en móvil. Se mantienen los modales centrales y
los avisos informativos inferiores derechos.

La exclusión síncrona impide envíos simultáneos. Se conserva la revisión capturada
en `If-Match`. Solo un acuse con identidad, estado BAJA y revisión válidos permite
anunciar éxito y actualizar el inventario. Una respuesta perdida, contradictoria
o inválida deja el intento bloqueado. La recuperación utiliza únicamente GET;
no repite la baja ni convierte una observación en prueba de quién cambió el estado.

El catálogo recuerda los intentos durante su montaje, incluso al cerrar/reabrir
el diálogo o al fallar una recarga posterior a un acuse válido. Una nueva consulta
no reactiva el botón de baja. Para otra intención debe revisarse la ficha vigente;
no se promete persistencia entre pestañas, reinicios o recargas completas.
Las respuestas tardías tras desmontaje o cambio de credenciales no publican
confirmaciones ni datos consultados. La API, sus permisos y controles de revisión
permanecen intactos.

Treinta pruebas nuevas cubren identidad, estados, revisiones, exclusión, acuses,
privacidad, recuperación y catálogo. Se conserva cada aserción anterior; solo el
fixture de sesión del ensayo antiguo de inventario se adapta al aislamiento nuevo.
Chromium comprueba los escenarios sintéticos a 320/390 px, incluidos controles
visibles y sin obstrucción. Es tráfico interceptado sobre la página de producción,
no una baja de vehículos reales. Los 28 escenarios reales anteriores, backend,
finanzas, OTP y herramientas siguen sujetos a su CI completo.

Ver VEHICULOS_BAJA_RECUPERACION.md. Continúan aceptación del negocio,
infraestructura definitiva, SLO/RPO/RTO e integraciones externas; esta mejora
no certifica capacidad ni despliega la aplicación.
