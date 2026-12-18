# Observación del trabajo de contraseñas

El endpoint existente `GET /metrics` incluye nueve series por proceso para el pool
de trabajo de contraseñas. No añade rutas ni activa servicios externos. Conserva
las siete series de presupuestos locales y las métricas anteriores de Prometheus.
La respuesta lleva `Cache-Control: no-store`.

| Serie `delivery360_password_work_…` | Tipo | Significado |
| --- | --- | --- |
| `capacity` | gauge | Reservas máximas configuradas del proceso |
| `reserved` | gauge | Reservas admitidas que todavía no se liberaron |
| `running` | gauge | Funciones ejecutándose en hilos de trabajo |
| `queued` | gauge | Reservas esperando un hilo disponible |
| `admitted_total` | counter | Reservas admitidas desde el inicio del proceso |
| `rejected_total` | counter | Intentos rechazados porque el pool estaba lleno |
| `completed_total` | counter | Funciones que terminaron, incluidas excepciones |
| `failed_total` | counter | Funciones que terminaron con una excepción |
| `withdrawn_total` | counter | Reservas liberadas antes de invocar la función |

Cada lectura obtiene una copia coherente bajo el bloqueo existente. Mantiene
`reserved = running + queued`, `admitted = reserved + completed + withdrawn` y
`failed <= completed`. La lectura no admite trabajo, cambia contadores, consulta
SQL/Redis, crea hilos, ejecuta hashes ni registra colectores globales. Las series
no tienen etiquetas: no incluyen cuentas, IP, contraseñas, hashes, tokens,
mensajes de error ni resultados devueltos por los trabajadores.

`completed_total` observa ejecución de CPU; no confirma autenticación, respuesta
HTTP ni commit SQL. Verificar una contraseña incorrecta devuelve `False` y cuenta
como ejecución completada sin excepción. Una cancelación mientras el trabajador
ya corre conserva la reserva hasta su salida real; no incrementa `withdrawn_total`.
Cancelar antes del inicio o fallar el despacho libera la reserva e incrementa
`withdrawn_total`. Una excepción dentro de la función incrementa tanto
`completed_total` como `failed_total`, conservando la excepción original.

## Consultas para el operador

Prometheus debe consultar cada proceso por separado y conservar su identidad de
target; no se deben sumar varias copias de la misma respuesta. Estos ejemplos son
consultas para evaluar en el entorno elegido, no alertas desplegadas ni umbrales
SLO aceptados:

```promql
delivery360_password_work_reserved / delivery360_password_work_capacity
```

Muestra la fracción de reservas ocupadas. Para distinguir CPU en ejecución de
espera por hilos compartidos, consultar `running` y `queued` juntos. Ocupar todo
el pool durante una ráfaga no demuestra que se deba reiniciar la API.

```promql
rate(delivery360_password_work_rejected_total[5m])
rate(delivery360_password_work_failed_total[5m])
rate(delivery360_password_work_withdrawn_total[5m])
```

Las consultas distinguen rechazos por capacidad, excepciones del trabajo y
reservas retiradas antes de empezar. Correlacionarlas con latencia, errores HTTP
y recursos del proceso. No interpretarlas como intentos de contraseña incorrecta
ni fallos de negocio. Los contadores se reinician al reiniciar el proceso y usan
la precisión numérica habitual de Prometheus; no son un registro contable.

La capacidad conserva `PASSWORD_WORK_CAPACITY` (predeterminado 4, rango 1–32).
Una saturación conserva HTTP 503 y `Retry-After: 2`. Salud/readiness, cuotas,
permisos, credenciales y el ciclo de vida de los trabajadores siguen iguales.
La instrumentación no modifica admisión, colas ni límites para mejorar una métrica.

## Verificación de imágenes y disponibilidad

`scripts/check_password_metrics.py --base-url http://127.0.0.1:8073` lee únicamente
`/metrics`. Exige puerto explícito y loopback HTTP, omite proxies del entorno y
no sigue redirecciones ni reintenta. Limita el cuerpo a 256 KiB y el timeout del
transporte a cuatro segundos por fase. Rechaza tipos, etiquetas, duplicados,
campos desconocidos, estados incoherentes y valores no finitos, negativos,
fraccionarios o superiores a 2^53. No refleja cuerpos, URLs ni errores privados.
No afirma un plazo total frente a un servidor que entregue datos lentamente.

El CI ejecuta el lector en las imágenes reales con y sin SDK opcionales, antes
y después de detener su Redis aislado: cuatro observaciones sin autenticación
ni escrituras de negocio. La disponibilidad de `/metrics` durante esa caída
permite observar el proceso aunque readiness devuelva 503. Las pruebas de ASGI
comprueban también métricas y liveness durante saturación real del pool.

Siguen pendientes la infraestructura definitiva, la conexión del sistema de
monitoreo y sus destinatarios, los umbrales acordados, la aceptación operativa y
el ensayo de carga representativo. No se despliega ni configura una alerta desde
esta entrega; las métricas por sí solas no certifican capacidad productiva.

## Diagnóstico combinado de la entrega 188

El comando de loopback `scripts/operational_snapshot.py` combina salud,
dependencias y las series existentes sin cambiar admisión ni cierre. Distingue
ocupación instantánea de reservas, retiro y fallo sync; no inventa conectividad,
resultados de negocio ni visibilidad entre procesos. Sus lecturas no son atómicas.
Ver DIAGNOSTICO_OPERATIVO_LOCAL.md para límites, códigos de salida y el ensayo de
caída Redis. Umbrales, scraping por proceso y alertas externas siguen pendientes.
