# Entrega 155 — Preparación de capacidad con datos conservados

El benchmark existente limita sus lectores concurrentes a cuatro. Se conserva
sin ampliar sus límites y se añade una herramienta separada para explorar hasta
50 lectores en el laboratorio aislado, como preparación para la referencia de
50 repartidores indicada por el usuario.

La nueva herramienta realiza tres lecturas secuenciales y una ráfaga balanceada
de hasta 51 lecturas adicionales. Mide el solapamiento real de llamadas del
cliente, conserva errores y métricas por ruta, comprueba las 26 tablas protegidas
y rechaza objetivos ajenos al laboratorio. Usa una sola cuenta SUPERADMIN; no
afirma probar 50 sesiones de repartidores ni carga sostenida. El umbral p95 sólo
se exige si se proporciona explícitamente. Los errores, incluido HTTP429, y los
cambios de datos protegidos producen un resultado fallido con informe privado.

La autenticación del benchmark se comparte sin cambiar sus validaciones. Diez
pruebas nuevas cubren límites, rechazo temprano de objetivos ajenos,
concurrencia observada, presupuesto de lecturas, errores, cambios de datos,
objetivos explícitos, conservación de informes y ejecución obligatoria en CI.
Se mantienen los dos ensayos anteriores, sus comandos y el timeout del paso.

No cambia lógica de aplicación, frontend, migraciones, locks, reglas monetarias,
OTP, permisos de GitHub o despliegue. El siguiente cierre de capacidad requiere
concurrencia, pedidos diarios, hardware y objetivos acordados; no se declara
producción completa por ejecutar una ráfaga exploratoria. Ver CAPACIDAD_LOCAL.md.
