# Entrega 314: panel privado, consultas independientes y ubicación controlada

Base conservada: entrega 313, PR #487, main
2f49581867c55f8265233f14d911cea621dcce0f. Su CI source 52397710273
está aprobado. Publicación 52410376474 cerrada con 19/19 controles;
ZIP, digests de ambos builders e inventarios AMD64/ARM64 contrastados con el lock.

El panel conserva estructura, colores y reglas financieras. La frontera REPARTIDOR
renueva su contenido al cambiar usuario, rol o credenciales. La actualización de
las cuatro consultas existentes se admite una sola vez, comprueba también cambios
de credenciales observados antes del render y conserva visible el panel mientras
consulta. Los resultados tardíos de otra sesión no recuperan datos privados.

El servicio correlaciona perfil, propietario de créditos y saldo, y propietario
del resumen operativo. Los créditos y la disponibilidad siguen procediendo de sus
lecturas exactas; las órdenes no se usan para calcular ganancias ni saldos.
Un resumen operativo contradictorio queda sin confirmar. Los perfiles históricos
sin propietario explícito conservan finanzas propias correlacionadas, pero nunca
habilitan GPS. Un estado online no booleano tampoco acredita disponibilidad.

Se muestran por separado los relojes de créditos y disponibilidad en Caracas,
además del corte operativo existente. Se explica que no forman una instantánea
conjunta. Un fallo parcial retira las cifras ausentes, conserva las fuentes que sí
se confirmaron y usa un único modal central para los errores de lectura del panel.
La recuperación explícita solo ejecuta GET; no inventa cero ni ausencia de órdenes.
Los errores internos no se presentan ni se registran en la consola de esta página.

Un fallo transitorio de perfil conserva el corte anterior con aviso de que no es
vigente, impide usar la ruta anterior y mantiene la intención local de ubicación.
Un 401, 403 o conflicto de propietario retira datos y la identidad GPS; el controlador
existente libera su captura local sin enviar una desconexión automática ni afirmar
un resultado del servidor. Iniciar una nueva captura queda bloqueado mientras el
perfil esté por confirmar; la desconexión explícita sigue el controlador existente.
No se modifican intervalos, admisión GPS, límites ni reintentos de presencia.

Los accesos a la ruta y al mapa comprueban la sesión antes de usar referencias
privadas. El mapa externo tiene nombre accesible, se abre solo por clic y separa
su ventana del documento de origen mediante noopener,noreferrer. Las tarjetas,
referencias largas, direcciones y accesos rápidos se adaptan al móvil.

La regresión mantiene consumidores financieros y controles de presencia e incluye
propietarios, campos históricos, fuentes parciales, actualización única, relojes,
credenciales, retiro de datos y captura local. El recorrido sintético de perfil
conserva sus casos y agrega seis de panel con API simulada y sin escrituras GPS.
El recorrido nativo de ganancias comprueba relojes contra las respuestas reales,
fallo financiero aislado, modal y recuperación GET sin nuevas mutaciones.

Sin cambios de backend, API, modelos, migraciones, permisos, dependencias, locks,
cuotas o presupuestos de CI. Se conserva el ensayo de 50 repartidores, 900 segundos,
15 órdenes y 30 tareas SLA con p95 global por endpoint de un segundo. La aceptación
humana y la capacidad del servidor definitivo permanecen pendientes.
Preparación: 23/35 (66%), doce criterios externos. El cierre identifica source y
árbol aprobados, integración normal, avance rápido local, respaldos y publicación
propia de imágenes en un estado separado.
