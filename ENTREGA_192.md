# Entrega 192 — comprobar capturas guardadas y revisar el mismo contenido

Publicación 191 verificada primero: main
`b1400a60c4ba3b59cb8c3e64c42c659112001cf0`, CI50403228212 con 17 jobs aprobados,
digests, inventarios publicados AMD64/ARM64 de 73 paquetes y ambas exportaciones
de caché completadas y cotejadas independientemente.

El comando nuevo comprueba los cinco archivos de una captura guardada y usa esos
mismos bytes para revisar dos versiones. Recalcula hashes, identidades, conteos
y transporte declarado, conserva los controles de publicación e historial y
rechaza paquetes incompletos, mezclados, alterados o con tipos ambiguos.

No contacta servicios externos ni aplica cambios. Conserva configuración,
entradas, salidas existentes y privacidad de errores. La consistencia de archivos
guardados no se confunde con autenticidad o compatibilidad; las banderas siguen
falsas. Los fallos de disco y cambios futuros de entradas no se certifican.

32 contratos nuevos y dos ejemplos CI verifican paquetes, historial, revisión y
diez recursos Kubernetes. Continúan 4.718 pruebas backend más dos omisiones
previstas de SDK, 591 controles tempranos, 4.384 frontend en 192 suites,
461 herramientas y los 28 escenarios con recuperación y ensayos de 50 cuentas.

El primer CI detectó seis admisiones frente a las siete esperadas en un ensayo
Redis existente. Una reproducción aislada con ACK tardío mostró seis respuestas
y siete débitos, un comportamiento de fallo cerrado. Solo el ensayo de atomicidad usa
ahora un plazo explícito de dos segundos; conserva las siete admisiones, los
cincuenta EVAL y todas las aserciones de cuota/TTL/estado. El plazo de producción
de 250 ms y sus pruebas específicas de incertidumbre y cancelación no cambian.

Backend operativo, frontend, infraestructura, dependencias, comandos y pasos CI
anteriores permanecen intactos. Salvo ese ajuste de fixture, también se conservan
las pruebas previas. Continúan infraestructura, origen de evidencias,
registro vivo, compatibilidad, SLO/RPO/RTO y aceptación; global 22/35 y rendimiento
2/4. Ver PAQUETES_PUBLICACION.md.
