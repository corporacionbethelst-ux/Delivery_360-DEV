# Entrega 176 — ventana fija Redis atómica y asíncrona

La ruta asíncrona de cuotas incorpora `fixed_window`: una operación Lua comprueba
el período con TIME de Redis, admite dentro del límite, actualiza el contador
y fija la caducidad en el límite de la ventana. Dos clientes simultáneos comparten
la misma cuota. Contar y caducar ya no son operaciones separadas en esta ruta.

Conserva el script y las claves deslizantes de 175. Ambas estrategias usan un
único contador de operaciones pendientes, el mismo cliente y el máximo de 64;
se mantiene el plazo de 250 ms y el rechazo sin reintentos ni cuota alternativa
ante saturación, fallo, confirmación incierta o respuesta inválida. La cancelación
libera la reserva sin devolver créditos que Redis podría haber confirmado.

Solo se retienen período y contador en un hash con clave opaca por identidad y
política. Los rechazos no incrementan el contador ni renuevan la caducidad. El
siguiente período empieza una cuota nueva; el retroceso del reloj rechaza sin
reiniciar crédito. Un estado parcial, corrupto o de otro tipo rechaza sin repararse.
La aritmética de contador/período admite las políticas enteras positivas de 32 bits.

Añade 33 contratos, incluidos 19 con Redis real seleccionado expresamente en
loopback/base15 y claves exclusivas. Cubren 50 llamadas desde dos clientes, límite
exacto, frontera temporal y Retry-After fraccional, reloj atrás, expiración sin
renovación, separación frente a deslizante, estados corruptos, confirmación perdida,
límites enteros y contrato HTTP/CORS para un consumidor que selecciona ventana fija.
Los casos de tiempo controlado conservan almacenamiento y Lua reales; otro usa
TIME del servidor sin sustituirlo. No usa FLUSHDB ni datos originales.

Se requieren 4.477 pruebas backend y 374 controles tempranos, conservando las
4.323 frontend, 171 herramientas, 28 escenarios, ensayo de 50 repartidores, restauración,
seguridad e inventarios. La evidencia se vincula al commit probado antes de integrar.

El middleware HTTP sigue usando ventana deslizante. El modo local continúa por
defecto; no se activa Redis ni se despliega la aplicación. Los nuevos consumos
fijos no migran cuotas locales/síncronas antiguas. Los adaptadores síncronos y
token_bucket siguen pendientes, además de carga sostenida, SLO, hardware final
y aceptación. Rendimiento conserva 2/4 y el cuadro global 22/35: esta mejora no
inventa cierres externos. Ver REDIS_LIMITES_HTTP.md.

Una regresión adicional reproduce una colisión real con otro espacio de nombres
deslizante válido. La etiqueta fija se coloca como sufijo no hexadecimal: no
puede confundirse con el digest final de ninguna clave deslizante, conservando
las claves anteriores de 175. El caso exige que ambos tipos coexistan en Redis.
