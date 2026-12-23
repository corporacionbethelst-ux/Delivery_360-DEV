# Entrega 211: claves locales de creación entre pestañas

La conservación explícita en IndexedDB guarda únicamente la cuenta y clave de
una creación incierta, usando el formato mínimo de la entrega 210. Vuelve a
comprobar el recordatorio v2 exacto antes y durante la escritura. Solo conserva
una referencia por cuenta; una transacción de lectura y escritura rechaza
cualquier espacio ocupado, incluso con datos dañados o la misma clave. No se
sobrescriben otras claves y no se convierte el nonce antiguo en una solicitud.

La consulta permite abrir y leer esa copia después de cerrar la pestaña. Leer,
aplicar y consultar son acciones separadas. Aplicar revalida la copia frente a
cambios de otra pestaña y solo prepara el campo; el GET del comprobante requiere
su propio botón. No se importa un borrador, crea un recordatorio, confirma una
orden ni reenvía una solicitud. Las cuentas permanecen separadas en la interfaz.

Desde la confirmación y la consulta se puede leer y retirar únicamente la copia
que coincide con un comprobante completo válido. No añade HTTP ni borra el
recordatorio de la pestaña. Una referencia distinta o dañada se conserva. Si no
hay un comprobante disponible, existe otra ruta manual: preparar su archivo,
confirmar que se guardó y que el resultado se revisó con un responsable, y
retirar solo esa referencia exacta. La descarga fallida no habilita la revisión.
Esta retirada no prueba un fallo, no cancela una orden y no confirma un resultado.
La existencia efectiva del archivo fuera del navegador depende del usuario.

Cada operación de almacenamiento tiene un límite de cuatro segundos. Cuenta,
rol, credenciales, contexto, cierre y desmontaje retiran resultados tardíos y
revalidan los límites antes de escribir. Las acciones de copia de la consulta se
mantienen en el pie fijo, con presentación compacta, para que permanezcan dentro
de la pantalla incluso al desplazar el comprobante en 320 px. Una transacción ya comprometida puede
conservar la clave de su cuenta original aunque se retire su confirmación visual;
no se afirma que pueda deshacerse un commit. Los errores son acotados en modal
central y los avisos informativos permanecen abajo a la derecha.

La copia es manual, opcional y limitada al origen y perfil de este navegador.
Puede ser borrada por el navegador; no sustituye un respaldo o el archivo externo.
El almacenamiento del origen no es una barrera frente a código que ya se ejecute
allí. No hay coordinación de creaciones de negocio entre pestañas o dispositivos.
Un espacio local ocupado no impide operar con el formulario o conservar archivos.

El navegador añade 30 casos en 320/390 px, IndexedDB real, dos pestañas activadas
por una señal común, archivos reales, tres roles, claves ocupadas/dañadas,
cuentas diferentes, retiros verificados y revisión manual. Conserva las 502
comprobaciones anteriores: 532 en 40 grupos. El laboratorio amplía a 34 escenarios,
con API real, pestaña nueva sin marcador, cambio de cuenta en el mismo navegador,
importe original USD 0,50 frente al precio vigente USD 0,70 y revisión manual sin
GET ni cancelación. Se cotejan los hashes de 28 tablas protegidas.

Backend, API, servicios, permisos, dependencias, SDK, OTP y protocolos anteriores
se conservan. Todos los archivos y comandos previos de pruebas permanecen.
La publicación de main210 se verifica antes de aplicar esta entrega; la fusión
exige el CI de la revisión final aprobado y el árbol probado vigente.
