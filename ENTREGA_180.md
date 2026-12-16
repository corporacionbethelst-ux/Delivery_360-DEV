# Entrega 180 — preparación de pruebas y lecturas sostenidas de cincuenta cuentas

La entrega 179 se cerró antes de desarrollar: main `4151c30`, CI 49644282281 aprobado,
imágenes por digest e inventarios AMD64/ARM64 de 73 paquetes verificados y ambas
exportaciones GHA completadas. Las pruebas previas de la fuente `06cb7f2` permanecen.

## Preparación de credenciales

La fixture test_user conserva una cuenta y una base independientes por prueba,
pero recibe un hash real de su contraseña fija mediante una fixture de sesión.
Solo se reutiliza ese valor inmutable de preparación. No se modifica, sustituye,
cachea ni reduce el costo de bcrypt de la aplicación; login, registro, cambios,
recuperación y pruebas criptográficas siguen ejecutando sus operaciones reales.
La colección previa encontró785 consumidores de test_user entre 4.615 casos.

Comparación local de los mismos 31 casos de documentos:29 cálculos de preparación
frente a 1;6,84 s frente a 0,25 s dentro de esos cálculos, y 9,54 s frente a3,04 s de
pared. Es una medición local controlada, no una predicción del tiempo completo
ni de capacidad productiva. Un control con una credencial de preparación distinta
debe hacer fallar el login positivo. CI conserva todos los casos y su orden y
publica 20 duraciones lentas para observar el costo restante.

## Lecturas prolongadas del laboratorio

scripts/local_rider_sustained.py verifica 50 JWT de usuarios persistidos distintos,
sus perfiles y órdenes propias no vacías y50 denegaciones de órdenes ajenas.
Después programa13 rondas de 100 lecturas con al menos10 s entre sus inicios:
1.300 lecturas medidas durante al menos 120 s. Cada ronda verifica ambos endpoints
para las50 identidades y registra muestras sin tokens, identidades o filas privadas.

No lanza rondas para recuperar retrasos. Fallos,429, propietario incorrecto,
latencia fuera del objetivo, ronda demasiado larga o presupuesto de admisión
agotado hacen fallar el ensayo. No reintenta peticiones ni rebaja cuotas. Espera
el cierre de las peticiones de la ronda y limpia sus 150 filas exclusivas incluso
si se pierde la salida del seed o falla la medición. Verifica28 tablas originales
antes y después; limpieza incompleta o cambios originales impiden aprobar.

El CI agrega un control independiente de los 28 escenarios existentes, con objetivo
local p95 ≤ 2.000 ms por endpoint/ronda, espera previa de una ventana de cuota y
un paso acotado a 6 minutos. El laboratorio dispone de 56 minutos, seis adicionales
por este control. Conserva el ensayo anterior de 400 lecturas, respaldo, revisión
visual, seguridad y todas las verificaciones anteriores. Los 23 contratos nuevos de
herramientas elevan esa suite a 194; backend sigue 4.613aprobados/dosSDKopcionales
omitidos,510 tempranos y frontend 4.323/189 suites requeridos antes de integrar.

La duración observada incluye pausas de cadencia; el rendimiento divide por toda
la fase medida. El informe separa cuentas autenticadas, trabajadores configurados
y máximo real de llamadas cliente. La admisión temporal se revisa entre rondas;
no promete cancelar un transporte HTTP activo en un plazo total estricto.

Este ensayo cubre lecturas prolongadas, no mezcla de negocio con GPS/escrituras,
logins, WebSocket ni infraestructura definitiva. R3/R4 siguen pendientes;
production_capacity_verified y sustained_business_load_verified permanecen `false`.
Rendimiento 2/4 (50%) y cuadro global 22/35 (~63%). No cambia aplicación, frontend,
permisos, dinero, esquema, paquetes ni despliegue. Ver PREPARACION_PRUEBAS.md,
RENDIMIENTO_LOCAL.md y OBJETIVOS_CAPACIDAD.md.
