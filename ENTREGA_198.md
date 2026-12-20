# Entrega 198 — edición y eliminación verificables de zonas

La integración exige verificar primero CI y publicación de la 197, main
`32bb664`, CI50667451239. El PR de esta entrega recoge el cierre con SHA de
artefactos, digests de ambos constructores e inventarios publicados AMD64/ARM64;
aprobar un PR no equivale a publicar las imágenes de su nuevo main.

La ficha conserva sus paneles y colores. El guardado reserva el envío antes de
esperar a React y confirma identidad y los nueve metadatos normalizados enviados.
El nombre admite 100 caracteres y el código 20, conservando espacios interiores;
se corrige el límite anterior de cinco caracteres del editor. Descripción vacía
se envía como null y las coordenadas desconocidas continúan como null, sin
inventar ceros. Se excluyen importes, factores y revisiones monetarias.

La eliminación comparte el mismo control entre ficha y catálogo. El servicio
conserva ahora el cuerpo de respuesta; solo confirma el UUID solicitado y el
mensaje fijo real del backend. La confirmación usa la identidad cargada, nunca
un nombre sin guardar. Un fallo posterior del catálogo conserva el acuse de
eliminación y no vuelve a ejecutar DELETE. La recarga es siempre explícita.

Resultados perdidos, acuses contradictorios, 404 de escritura, 409 desconocido
y otros fallos ambiguos bloquean nuevas escrituras del flujo, incluso al cerrar
y reabrir. La consulta GET se dirige al ID original y no repite PATCH/DELETE.
Encontrar una ficha o recibir 404 no atribuye el resultado a la solicitud previa;
la barrera permanece. Salir o recargar descarta esa barrera local. No se añade
idempotencia persistente ni revisión condicional de metadatos.

Rechazos conocidos 400/422 permiten corregir y decidir un envío explícito.
401/403 retiran el borrador. Cuenta, rol, credenciales, navegación a otra ficha
y desmontaje descartan respuestas tardías. Las lecturas también tienen reserva
inmediata y validación de identidad antes de reemplazar el formulario.
Una respuesta inicial inválida no presenta un borrador por defecto. Los errores
remotos usan textos privados fijos en modales centrales; el éxito usa el canal
informativo inferior derecho. El éxito no programa redirecciones ni consultas.

Operador conserva catálogo, ficha y consultas independientes de tarifas/factores;
sus controles de escritura siguen ocultos. En el catálogo, una eliminación
pendiente tiene acceso propio aunque la fila desaparezca o se filtre, bloquea
otra eliminación y evita abrir simultáneamente el alta. Solo una recarga válida
y explícita libera una eliminación ya confirmada para preparar otra operación.

84 contratos nuevos y 20 escenarios Chromium sintéticos en 320/390 px cubren
estos caminos. El ensayo nuevo registra diez PATCH, ocho DELETE, 32 GET
operativos y 22 capturas, sin escrituras financieras. Los quince casos anteriores
de flota y sus nombres permanecen; se adaptan sus comprobaciones a errores
privados centrales y a la recarga explícita. Los contratos previos de corrección
usan un rechazo conocido; los resultados ambiguos se cubren con bloqueo.
Todos los comandos anteriores de CI se conservan y solo se añade el nuevo ensayo.

Backend, API, migraciones, dependencias, finanzas y OTP permanecen intactos.
La protección entre pestañas/sesiones y los cambios concurrentes del mismo campo
siguen necesitando idempotencia y un contrato de servidor apropiado; esta entrega
no presenta las revisiones de tarifas/factores como revisión de metadatos.
Continúan aceptación humana, infraestructura, proveedores y SLO/RPO/RTO.

Ver ZONAS_OPERACIONES_VERIFICABLES.md y AVANCE_198.md.
