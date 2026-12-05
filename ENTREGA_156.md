# Entrega 156 — Sesiones y lecturas por rol en el laboratorio

La entrega 155 exploró hasta 50 llamadas concurrentes usando una cuenta de
gestión. Este bloque complementa esa evidencia con cuatro sesiones reales
del laboratorio: Superadmin, Gerente, Operador y Repartidor. No afirma haber
medido 50 sesiones de repartidores.

La nueva herramienta autentica y verifica identidades distintas, vincula el
perfil del repartidor con su sesión y ejecuta 24 lecturas autorizadas en etapas
de uno y cuatro trabajadores. Valida los metadatos de paginación y exige que
las órdenes propias mantengan el propietario y ambas referencias de asignación.
Comprueba aparte cuatro rechazos HTTP403 por rol. Un acceso inesperado o una
contradicción de propietario impide aprobar el ensayo.

Se reutilizan el transporte y las métricas anteriores: el cliente base conserva
sus rutas por defecto, la autenticación conserva Superadmin como perfil por
defecto y la ráfaga anterior conserva su distribución de tres rutas. Las rutas
adicionales están limitadas al cliente del nuevo ensayo. Se añade un comando
al paso obligatorio de medición sin quitar los anteriores ni alterar permisos,
timeouts, rate limits, seguridad, restauración o limpieza.

Catorce pruebas nuevas cubren sesiones, identidades duplicadas, perfil ajeno,
asignaciones contradictorias, accesos inesperados, cambios de datos, límites,
transporte sanitizado, archivos privados y objetivos p95 explícitos. Se compara
el estado de 26 tablas protegidas y no se guardan credenciales o filas en el
informe. El login sí modifica metadatos de autenticación.

No cambia aplicación, frontend, migraciones, locks, reglas financieras, OTP o
despliegue. La aceptación de capacidad comercial sigue necesitando concurrencia,
pedidos diarios, hardware, objetivos y un escenario sostenido representativo.
Consultar CAPACIDAD_LOCAL.md para uso y límites.
