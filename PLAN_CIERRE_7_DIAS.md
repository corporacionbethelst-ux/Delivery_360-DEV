# Plan de cierre en siete días

Objetivo: cerrar los pendientes técnicos y reunir evidencia suficiente para una
decisión de salida. El calendario es una meta de trabajo; no sustituye pruebas
ni garantiza producción si faltan infraestructura o aceptación.

Dato confirmado por el usuario: **50 repartidores**. Falta confirmar si estarán
conectados simultáneamente, pedidos diarios y concurrencia de cuentas de gestión.
No confundir número de cuentas con capacidad medida ni inventar objetivos de
latencia para declarar aprobada una prueba.

| Día | Frente | Evidencia de cierre | Responsable |
| --- | --- | --- | --- |
| 1 | Dependencias, imágenes y auditoría | Locks con hashes, instalación limpia de ambos perfiles, inventarios reales coincidentes y CI aprobado | Desarrollo |
| 2 | Capacidad para la operación inicial | Escenario acordado para 50 repartidores, volumen, concurrencia, hardware y objetivos; ejecución medida sin alterar datos originales | Desarrollo + responsable operativo |
| 3 | Aceptación por roles | Superadmin, Gerente, Operador y Repartidor completan casos y registran fallos reproducibles | Usuario + desarrollo |
| 4 | Operación monetaria | Cobro y verificación manual USD/VES, BCV, efectivo/transferencia/pagomóvil, devolución con moneda y tasa originales, conciliación administrativa aceptada | Responsable administrativo + desarrollo |
| 5 | Entorno previo a producción | Servidor/dominio definidos, TLS, secretos, almacenamiento, monitoreo y plan revisado en staging | Responsable de infraestructura + desarrollo |
| 6 | Recuperación y proveedores habilitados | Restauración ensayada en el entorno objetivo; prueba real de los servicios externos que se decida usar | Infraestructura + responsables de proveedores |
| 7 | Candidato final | CI de fuente exacta, imágenes verificadas, fallos bloqueantes cerrados y aceptación documentada | Usuario + desarrollo |

El usuario venía trabajando localmente y no tenía servidor/dominio. Hasta que
esa decisión cambie, se avanza con candidato y pruebas locales; no se marca
staging o producción como completados. No ejecutar un despliegue por el solo
hecho de que exista este calendario.

Casos mínimos de aceptación:

- Consultar `/manager/operations/orders`, filtrar, paginar y exportar sin errores
  de carga o identidades; comprobar acceso autorizado por cada rol.
- Crear una orden, revisar su precio y recuperar el resultado de una respuesta
  perdida sin duplicar la creación.
- Asignar y recorrer estados; cerrar con OTP correcto, rechazar uno incorrecto
  y recuperar el estado sin repetir un cierre confirmado.
- Programar turno, registrar asistencia y recuperar comprobantes. Cancelar una
  confirmación conserva el estado; avisos no cubren sus controles.
- Conciliar cobros y devoluciones manualmente, preservando importes, moneda,
  tasa original y trazabilidad; comprobar exportación y saldo esperado.
- Restaurar una copia aislada y consultar órdenes y comprobantes desde la UI,
  verificando datos, documentos y permisos.

Registrar cada caso con versión/commit, rol, resultado esperado y observado,
fecha y evidencia sin credenciales, OTP ni datos privados. Un fallo requiere
página, acción, mensaje, HTTP y request ID si existe. Los resultados pendientes
no cuentan como aprobados.

La conciliación bancaria automática es una ampliación: el inicio acordado usa
verificación manual. Firebase/Twilio necesitan pruebas reales sólo si se decide
habilitarlos para esa salida; pruebas offline y SDKs instalados no homologan
proveedores. Un benchmark de lecturas del laboratorio no certifica 50 usuarios
concurrentes ni la capacidad comercial del servidor.
