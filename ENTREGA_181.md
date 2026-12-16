# Entrega 181 — presencia GPS, desconexión confirmada y continuidad de sesión

La entrega 180 se cerró primero: main `cb6ad40`, PR #422, CI 49683456830 aprobado;
publicación por digest, inventarios AMD64/ARM64 de 73 paquetes y exportaciones GHA
verificados. Se conservan las evidencias de la fuente `6ee7259`.

## Correcciones reproducidas

Seis diagnósticos sobre la página anterior reprodujeron: dos envíos GPS admitidos
simultáneamente, desconexión adelantada a una escritura pendiente, una petición
iniciada después de desmontar la página, intentos repetidos tras 429, admisión por
un salto del reloj del equipo y desconexión aparente ante un ACK contradictorio.
Los mismos casos se incorporan como regresiones de la página corregida.

Antes de reanudar GPS se valida el propietario del perfil y su coherencia con
las respuestas financieras disponibles. Un perfil contradictorio no inicia GPS.
Si un perfil histórico omite el propietario, conserva las lecturas financieras
verificadas y deshabilita GPS con «Perfil de ubicación por confirmar».

El controlador de presencia admite una escritura GPS por intención de conexión.
Los callbacks del watch respetan 15 segundos monotónicos desde la admisión, también
si la respuesta es 429. No guarda una cola de coordenadas ni recupera envíos
omitidos. Una nueva conexión manual obtiene una posición y confirma su heartbeat
antes de iniciar el watch. Conserva las opciones anteriores de GPS y un único
fallback de menor precisión ante el timeout inicial. Un perfil previamente en
línea muestra la ubicación pausada. Consultar el panel no solicita permisos GPS
ni cambia disponibilidad: permite activar ubicación o desconectarse sin GPS
mediante acciones explícitas. Actualizar cifras del mismo perfil no reemplaza
la intención local con un snapshot viejo.

Desconectar retira los callbacks, limpia incluso watch ID 0 y espera la petición
GPS ya iniciada antes de solicitar offline. Muestra «Confirmando desconexión»
hasta recibir `is_online:false`. Un fallo de transporte o ACK contradictorio
mantiene «Desconexión sin confirmar» y permite reintentar explícitamente; no
anuncia éxito ni reinicia GPS. Los cambios de perfil, credenciales y desmontaje
retiran continuaciones antes de nuevas peticiones, watchers o mensajes. Un
refresh verificado de tokens de la misma sesión conserva el watch.

## Mensajes y presentación

Los errores usan FeedbackHost con modal central y texto seguro; las confirmaciones
usan el aviso informativo inferior derecho. No se exponen errores internos del
servidor. El estado tiene anuncio accesible y los controles admiten etiquetas
largas en móvil. Se conserva la estructura y el color del panel, sus importes
USD exactos, órdenes, accesos y reglas financieras.

## Verificación antes de integrar

61 controles nuevos: 40 del controlador, 11 del hook y 10 casos de la página.
Se requiere toda la suite frontend de 4.384 casos / 192 suites, tipos y build; los
4.613 casos backend y dos omisiones SDK previstas,510 controles tempranos y194
herramientas permanecen. El workflow añade una prueba independiente de Chromium
sobre el frontend compilado, con API/GPS sintéticos, escritura pendiente,429,
desconexión incierta, retiro por credenciales y geometría/capturas 320/390.
No sustituye los controles anteriores ni usa datos o servicios externos reales.

Se conservan los 28 escenarios reales,50 cuentas / 400 lecturas y las 1.300 lecturas
prolongadas de 180, respaldo/restauración, cobertura, seguridad e imágenes ARM/AMD.
Los resultados y capturas del commit exacto se revisan antes de integrar main.

## Límites y pendientes

Una petición ya admitida en el servidor no se deshace desde el navegador. Esperar
el transporte ordena las operaciones del cliente; ante pérdida del ACK no prueba
el orden final de commits de peticiones que el servidor aún estuviera procesando.
La interfaz conserva incertidumbre cuando no puede confirmar offline. No añade
un protocolo de revisión de presencia entre varios dispositivos ni sustituye las
verificaciones de propietario, documentos, estado y sesión del backend.

No certifica carga mixta GPS/órdenes, login, WebSocket, hardware ni aceptación
productiva. Rendimiento sigue 2/4 (50%) y global 22/35 (~63%); R3/R4, infraestructura,
SLO y validación por responsables siguen pendientes. No cambia esquema, backend,
dinero, dependencias ni despliegue. Ver PRESENCIA_REPARTIDOR.md.
