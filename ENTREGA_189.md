# Entrega 189 — preparación verificable de reversión de imágenes

Se verificó primero la 188: main `dfd2a41`, CI50216789415 con 17 jobs aprobados,
digests publicados, inventarios AMD64/ARM64 de 73 paquetes coincidentes con el
lock auditado y exportaciones GHA completadas. Tras el reinicio del entorno se
reconstruyeron las comprobaciones desde GitHub; la copia original 174 se conservó.

El nuevo `scripts/rollback_plan.py` prepara un documento offline usando imágenes
actuales/anteriores y el plan actual aprobado. Cambia solamente los digests de
backend/frontend; conserva TLS, secretos referenciados, storage, probes, permisos,
réplicas y dominio. Rechaza entradas contradictorias, drift, tags mutables,
registros ajenos, JSON ambiguo y modificaciones ajenas a las imágenes.

El CLI no contacta un clúster ni la red y no ejecuta despliegues, migraciones o
restauraciones. Lee entradas acotadas y crea una salida nueva tras validarlas;
conserva los archivos existentes y omite datos privados en sus errores. El plan
no certifica publicación, antigüedad o compatibilidad de versiones: esas
comprobaciones quedan expresamente pendientes para el responsable operativo.

27 contratos nuevos y dos ejemplos de CI verifican configuración, privacidad,
formatos y conservación de archivos. Los objetivos de staging/producción se
validan offline con Kubernetes 1.34 y se conservan en un artefacto separado.
También se ensayó offline la preparación con los manifiestos publicados reales
188/187 y su relación de historial, sin aplicar cambios. Continúan todas las pruebas anteriores: 4.718 backend y dos omisiones previstas
de SDK, 591 controles tempranos, 4.384 frontend en 192 suites, 355 herramientas y
28 escenarios funcionales, incluidos recuperación y ensayos con 50 cuentas.

No cambian backend, frontend, dependencias, esquema, dinero, OTP, cuotas ni Lua.
No se despliega la aplicación ni se certifica una reversión productiva. Siguen
infraestructura, compatibilidad, SLO, RPO/RTO y aceptación real; global 22/35 y
rendimiento 2/4. Procedimiento en REVERSIÓN_OFFLINE.md.
