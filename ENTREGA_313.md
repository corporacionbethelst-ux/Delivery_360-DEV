# Entrega 313: productividad privada y recuperación de consultas

Base conservada: entrega 312, PR #486, main
b7dda07499dedab13988297fbb6bdd5f5c72021e. Su source aprobado es
 af5bbb9ec2970872c7bf943818684aaebaae30e1, CI 52377641612.
Antes de integrar se comprueba por separado su publicación 52390916268.

Mi Rendimiento conserva su estructura, gráficos y colores. La frontera de acceso
solo monta consultas para REPARTIDOR y renueva el componente al cambiar identidad,
rol o credenciales. Un envío tardío de una consulta anterior no recupera sus datos.
La admisión de cada actualización comprueba también las credenciales antes de
que React procese un cambio observado en el almacenamiento.

El servicio correlaciona usuario, perfil, propietario financiero y asignación de
cada orden. Rechaza identidades ausentes, contradictorias o duplicadas. Los niveles
y puntos no verificables permanecen desconocidos. Los créditos USD registrados
siguen procediendo del reporte financiero exacto; no se calculan con las órdenes.
Se conserva el límite de 200 órdenes y la advertencia de actividad incompleta.

Las fechas heredadas sin zona se interpretan como UTC. El calendario solo acepta
America/Caracas. La pantalla distingue duración desconocida de cero y cuantifica
finalizaciones ausentes, inválidas o posteriores al corte. El reloj financiero se
presenta en Caracas y queda explícito que perfil, órdenes y finanzas son lecturas
independientes, sin prometer una instantánea conjunta.

Actualizar conserva la última consulta y mantiene montado el historial independiente
de entregas y bonos. Un bloqueo inmediato evita actualizaciones dobles. Un fallo
transitorio conserva el corte anterior con aviso de actualización pendiente y modal
central; el reintento explícito realiza solo GET. Un 401, 403 o propietario
contradictorio retira los datos privados. Los errores internos no se presentan.
La primera consulta fallida nunca se convierte en actividad vacía ni valores cero.

Las tarjetas monetarias y la leyenda se adaptan al móvil. El gráfico de calidad
conserva una altura definida para dibujarse; el navegador comprueba dimensiones
visibles de ambos gráficos, además de ausencia de desbordamiento a 1440/390/320.

La regresión enfocada prueba contratos, propietarios, datos ausentes, calendarios,
permisos, actualización única, continuidad del historial, credenciales y recuperación.
El recorrido sintético existente de perfil conserva sus siete casos y los cinco
documentales, y ejecuta cinco controles nuevos de productividad con API simulada.
El recorrido nativo de ganancias añade únicamente lectura fallida y recuperación
GET de productividad, sin nuevas mutaciones ni escenarios omitidos.

Sin cambios de backend, API, modelos, migraciones, permisos, dependencias, locks,
cuotas o presupuestos de CI. Se mantiene el ensayo acordado: 50 repartidores,
900 segundos, 15 órdenes y 30 tareas SLA, p95 global por endpoint de un segundo.
La preparación productiva sigue en 23/35 (66%): doce criterios externos pendientes.
El cierre registra el source y árbol aprobados, merge normal, sincronización local,
respaldos y estado separado de la publicación propia de imágenes.
