# Entrega 164 — Autorización uniforme de GPS y conexión

Las cinco escrituras de ubicación y conexión usan una política compartida:
ubicación simple, heartbeat de repartidores, telemetría, tracking y online/offline.
El repartidor informa sobre su propio perfil; Gerente y Superadmin conservan
acceso administrativo. Operador, Auditor, Cliente y un rol ausente no reciben
permiso de escritura por conservar una relación con un perfil de repartidor.

El rol se comprueba antes de consultar al repartidor. La validación sintáctica
de parámetros del framework conserva su precedencia. La propiedad se comprueba sobre el recurso cargado y antes de modificar datos,
consumir el límite GPS o publicar posiciones. Se conserva la autenticación y se
usa su identidad vigente; un claim de gerencia en el JWT no reemplaza el rol
leído de la base de datos. Una cuenta sin rol sigue sujeta al rechazo de la capa
de autenticación; los controles internos también rechazan roles ausentes.

Las lecturas y la operación de pedidos del Operador mantienen su política
anterior. La edición general del perfil conserva su comprobación independiente.
La activación por documentos, suspensión, cambio online/offline, coordenadas,
precisión, unidades, almacenamiento, UTC y broadcasts legítimos mantienen sus
reglas. No cambia rutas, parámetros, modelos OpenAPI, dependencias de autenticación,
interfaz, dinero, esquema de base de datos o dependencias de paquetes.

Los 85 contratos nuevos usan HTTP y SQLite aislado. Verifican roles sin permiso
con identidad propia y ajena, acceso permitido de gerencia y del propietario,
rechazo de un repartidor ajeno, datos conservados y ausencia de broadcasts o
consumo del límite GPS al rechazar. Quince casos montan la autenticación real,
con JWT firmado y rol leído de filas persistidas. De las 85 pruebas, 55 fallan
sobre el código anterior y 30 ya conservaban el resultado esperado.

La aceptación operativa, capacidad representativa, infraestructura y homologación
de proveedores continúan pendientes; las pruebas de laboratorio no las sustituyen.
