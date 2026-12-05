# Entrega 154 — Runtime bloqueado, inventarios y cierre coordinado

El fallo de dependencia transitiva de la entrega 153 demostró que las mismas
entradas podían instalar un runtime distinto días después. Esta entrega fija
el grafo runtime completo en dos perfiles con hashes: 73 paquetes base y 105
con proveedores opcionales. La resolución se comprobó para Python 3.11 en
Linux amd64/arm64 y se instaló en dos entornos limpios con inventarios exactos,
`pip check` y petición ASGI aprobados.

Docker, auditorías y restricciones de desarrollo comparten ese grafo. Un
verificador rechaza entradas o locks desactualizados, hashes incorrectos,
cambios de inventario, dependencias extra y sustituciones del perfil base.
Reconoce LF/CRLF para checkouts Windows y exige plataforma Linux/Python 3.11
al certificar el inventario instalado.

CI captura paquetes e identidad de las imágenes reales. Añade controles ARM64
para ambos perfiles: inventario, ASGI, importación de API y extensiones, y SDKs
offline. Este nuevo trabajo forma parte del gate obligatorio de release.
Tras publicar, el backend se verifica por digest en ambas arquitecturas sin
iniciar la API, usar credenciales de negocio o montar volúmenes de datos.
El trabajo de verificación publicada tiene únicamente lectura de código y
paquetes y usa el token del workflow para GHCR; no amplía permisos globales ni
escritura en el registro. Permite comprobar también paquetes privados.

Se mantiene el pin OpenTelemetry API 1.45.3, las reglas USD/VES/BCV, OTP,
permisos, tiempos y recorridos del laboratorio. No cambia lógica de negocio,
frontend ni migraciones. El bloqueo no cubre completamente APT, imagen base o
herramientas de compilación y no certifica capacidad de producción.

`PLAN_CIERRE_7_DIAS.md` organiza aceptación, capacidad, infraestructura,
recuperación y proveedores. La referencia confirmada es 50 repartidores; se
mantienen pendientes concurrencia y volumen hasta recibir esos datos. No se
declara el sistema completo ni se despliega por adoptar ese calendario.
