# Entrega 194 — preparación fiable de dependencias de CI

La publicación de la entrega 193 debe quedar verificada primero: main
`9c6f2c6d87bb71c5c1e8b85ffa089273b5b699c4`, CI50434814321. Su primer intento
falló al obtener Redis de Docker Hub por un timeout antes de arrancar las pruebas
del contenedor con proveedores. Se conserva ese fallo y se repiten los trabajos
fallidos, sin omitir controles ni cambiar el código aprobado.

La entrega agrega preparación explícita de PostgreSQL/PostGIS y Redis antes de
iniciar los contenedores de prueba. Solo las descargas admiten hasta tres intentos,
con 45 segundos por comando y esperas de uno y dos segundos. Los errores conocidos
de autenticación, permisos, certificados o manifiestos detienen el proceso.
Los fallos desconocidos también detienen la preparación; no se convierte cualquier
error en un reintento. El proceso completo tiene además un límite externo de siete
minutos. La cancelación no se transforma en otro intento.

Tras cada descarga se comprueba el digest identificado de la imagen local.
Los contenedores arrancan con `--pull=never`: no hacen otra descarga implícita
fuera del límite. El arranque y las comprobaciones reales de PostgreSQL/Redis no
se repiten ni se omiten. Cada perfil conserva un informe de las referencias,
digests y número de intentos en su propio artefacto. El informe se escribe solo
cuando ambas dependencias están preparadas.

Los mensajes del daemon se capturan de forma privada y se limitan en memoria;
no se imprimen credenciales, URL privadas ni cuerpos remotos. El CLI no sobrescribe
informes y falla con un mensaje fijo. Las imágenes admitidas son las dos públicas
de prueba ya utilizadas por el proyecto. Observar su digest no equivale a fijar
los tags, autenticar una firma o desplegar una aplicación.

25 contratos nuevos y la suite completa de 486 herramientas comprueban los límites,
la clasificación de errores, la privacidad, los informes y la integración CI.
Backend, frontend, dependencias de aplicación, dinero, OTP, permisos y todos los
ensayos anteriores permanecen intactos. Continúan sujetos a la aprobación del CI
completo, inventarios AMD64/ARM64, escenarios funcionales y revisión visual.

Ver DEPENDENCIAS_CI.md. Continúan infraestructura definitiva, aceptación,
integraciones externas y SLO/RPO/RTO; no se certifica capacidad productiva.
