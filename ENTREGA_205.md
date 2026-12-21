# Entrega 205: copia local explícita de solicitudes pendientes

La publicación de la 204 se verificó antes de modificar código: main
`2c402727be8fee304f01be49c387f3abaf599511`, ejecución 50825638017 con 17 trabajos
aprobados. Manifiesto e inventarios publicados cotejados por tamaño, SHA256 y
revisión; digests de ambos constructores, cachés completas e inventarios del
lock AMD64/ARM64 (73 paquetes). Evidencia externa: publication204-closed.json.

Una eliminación incierta permite **Conservar copia en este navegador**. Es una
acción voluntaria, separada del diario de la pestaña y del archivo descargable.
IndexedDB conserva únicamente versión, cuenta, zona, revisión y clave. La reserva
por cuenta y la comprobación de ocupación comparten una transacción readwrite:
dos pestañas no sobrescriben sus copias, incluso si intentan conservarlas juntas.

El catálogo permite leer explícitamente la copia de la cuenta actual y
recuperarla en la pestaña, sin consultar el servidor ni reenviar la eliminación.
No reemplaza un diario de pestaña ocupado. La lectura de copias permanece disponible
con una solicitud incierta; se bloquea mientras hay un envío o consulta en curso. Se vuelve a leer la copia antes de
importarla para rechazar cambios desde su revisión anterior.

La copia se puede verificar mediante GET explícito del comprobante. Solo un
resultado completo para su cuenta, clave, zona y revisión habilita retirarla.
La retirada vuelve a validar el comprobante y compara la identidad dentro de
la misma transacción que borra la copia. No elimina el comprobante del servidor
ni modifica el diario de la pestaña. 404, error, denegación, contradicción o una
copia cambiada no autorizan borrarla.

Las operaciones de almacenamiento tienen tiempo acotado y cierran conexiones.
Lecturas tardías quedan cercadas por cuenta, credenciales, secuencia, cierre,
desmontaje y operación activa. La rotación de credenciales cierra la vista y
retira datos privados. Se conservan modales centrales y estilo violeta/cian;
los avisos breves usan la notificación existente.

**Límites:** la copia es voluntaria, local al perfil/origen del navegador y puede
perderse al borrar datos, usar navegación privada o por políticas de almacenamiento.
No contiene credenciales ni datos de formularios. No es respaldo automático,
prueba del servidor, coordinación de escrituras de negocio entre pestañas o
dispositivos ni recuperación de PATCH. Hay que conservar también el archivo
externo. La atomicidad de la reserva local no añade idempotencia de negocio.

Backend, API, migraciones, dependencias, finanzas y OTP permanecen intactos.
Los comandos y casos anteriores de CI se conservan. Las pruebas nuevas cubren
contratos y recorridos móviles con IndexedDB nativo; las APIs del nuevo recorrido
son interceptadas y sus POST no son escrituras reales de negocio. El laboratorio
existente con API real y recuperación se ejecuta por separado.

La integración requiere pruebas completas aprobadas y verificación independiente
del árbol integrado. El avance productivo conserva 22/35 criterios (63%): esta
mejora no sustituye aceptación humana, infraestructura ni proveedores reales.
