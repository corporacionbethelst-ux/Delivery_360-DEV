# Entrega 206: recuperación explícita con la misma clave

La publicación de la 205 se verificó antes de modificar código: main
`f95003213cbb85d97a195f3c4e621869cba62878`, ejecución 50853859729, sus 17 trabajos
aprobados, manifiesto e inventarios publicados por tamaño/SHA256/revisión,
digests de ambos constructores, cachés completas e inventarios AMD64/ARM64 del
lock (73 paquetes). Evidencia externa: publication205-closed.json. PR #447 actualizado.

Una eliminación incierta conserva su consulta explícita del comprobante. Solo
si esa consulta devuelve 404 se ofrece revisar un reenvío. Prepararlo no genera
HTTP. Una segunda confirmación explícita reenvía únicamente la cuenta, zona,
clave y revisión originales; no crea otra clave ni sustituye el diario pendiente.

El servidor ya serializa por actor/clave y confirma eliminación y comprobante
en una transacción. Los ensayos PostgreSQL existentes verifican llamadas
concurrentes con la misma clave, devolución del mismo comprobante después de
desaparecer la zona y conservación de los efectos sobre repartidores. Esta entrega
reutiliza ese protocolo; no modifica backend, permisos ni migraciones.

**La confirmación puede ejecutar la eliminación por primera vez si la solicitud
original no llegó a ejecutarse.** El modal muestra ID y clave, explica la liberación
de repartidores y exige una decisión explícita. Si ya se confirmó esa identidad,
el servidor devuelve el comprobante existente. Su resultado completo debe coincidir
con actor, clave, zona y revisión antes de mostrar éxito o retirar el diario.

El diario se comprueba antes de preparar y antes de enviar. Una ausencia, cambio,
corrupción, cuenta distinta o almacenamiento inaccesible bloquean ese reenvío sin
reemplazar datos. El estado sending se reserva síncronamente para evitar doble
clic. Respuestas tardías se retiran al cambiar cuenta, rol, credenciales o desmontar.

Un error de reenvío conserva el diario y exige otra consulta antes de decidir un
nuevo intento. 401/403 retiran datos privados sin borrar la identidad pendiente.
Un resultado contradictorio no confirma. Cerrar la revisión no envía nada; al
recargar se conserva la identidad y hace falta otra consulta explícita. La copia
local y el archivo externo mantienen su formato y su retirada verificada.

No hay reenvíos automáticos ni reintentos de PATCH, creación de zonas u otras
operaciones. 404 no demuestra que el primer envío haya terminado. La idempotencia
del servidor solo cubre la misma identidad; no deduplica claves distintas ni
coordina otros clientes, pestañas o dispositivos. Las copias siguen siendo
voluntarias y sujetas al almacenamiento del navegador.

Se conservan comandos y archivos de prueba anteriores. Se añaden contratos y
escenarios móviles con API interceptada; el laboratorio existente con API real
y recuperación se ejecuta por separado. Tipos, lint, compilación, CI completo y
revisión visual son requisitos de integración.

El avance productivo mantiene 22/35 criterios (63%); siguen pendientes aceptación,
infraestructura definitiva, proveedores y acuerdos SLO/RPO/RTO.
