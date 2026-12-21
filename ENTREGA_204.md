# Entrega204 — archivo de recuperación de solicitudes pendientes

Base mainf15ec47(entrega203). CI push50799047423 aprobado17trabajos. La
publicación203 se cotejó antes de integrar204: ZIPrelease-images17441821331 e
inventarios17441573088 por tamaño/SHA256/revisión, digests de ambos constructores,
cachés terminadas y73paquetes bloqueados AMD64/ARM64. Evidencia independiente en
workspace/scratch/entrega204/publication203-closed.json.

## Flujo

Una eliminación con resultado incierto ofrece Guardar archivo de recuperación.
La descarga explícita conserva únicamente versión, cuenta, zona, revisión original
y clave. No incluye tokens, nombres ni borradores y no confirma una eliminación.
La reserva de la pestaña permanece intacta y la descarga no genera HTTP de negocio.

El catálogo ofrece Recuperar solicitud desde archivo. Solo Gerente/Superadmin
con sesión activa pueden cargar un registro de la misma cuenta. El archivo debe
contener el esquema exacto y no superar1KB. Una reserva existente, un formato
incompatible o almacenamiento rechazado impiden importar sin sobrescribir datos.

Tras cargarlo se muestra el modal de resultado pendiente y se bloquean nuevos
envíos de esa pantalla. No se consulta ni reenvía automáticamente. El usuario
consulta explícitamente el comprobante; cuenta/clave/zona/revisión y resultado
completo deben coincidir.404, error o contradicción conservan el bloqueo. Solo
un comprobante válido confirma y retira la reserva correspondiente.

Los UUID de cuenta equivalentes en mayúsculas se vinculan al identificador de
la sesión, manteniendo consultable el registro recuperado.

La lectura asíncrona del archivo queda vinculada a la cuenta y generación de
credenciales. Cerrar, desmontar, cambiar de cuenta, rotar credenciales o iniciar
otra operación descarta una lectura tardía. El controlador observa únicamente
avisos de importación de su cuenta y vuelve a validar el registro almacenado.

## Límites y preservación

Es recuperación manual: hay que descargar y conservar el archivo antes de cerrar
la pestaña. sessionStorage sigue limitado a una pestaña; no hay coordinación
entre pestañas/dispositivos ni respaldo automático tras cerrar el navegador.
El archivo no prueba que un envío terminó, no autoriza otra eliminación y no
sustituye los permisos ni comprobantes del servidor. Conservarlo como referencia
privada de operación y usar siempre su cuenta original.

Las ediciones PATCH no se exportan. No se reemplaza una reserva incierta ni se
ofrece borrarla para reenviar. Backend,API,migraciones,dependencias y comandos
previos deCI permanecen; se añaden contratos y escenarios móviles de archivo.
Modales centrales y colores actuales conservados. Ver PRUEBAS_204.md/AVANCE_204.md.
