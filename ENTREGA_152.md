# Entrega 152 — Dependencias verificables del CI

Las acciones principales de CI y del despliegue manual usaban runtimes antiguos,
y la carga SARIF todavía dependía de CodeQL Action v3. Esta entrega actualiza
las acciones JavaScript a revisiones que declaran Node 24 y utiliza CodeQL v4
para cargar los mismos informes Trivy de backend y frontend.

Las 13 acciones directas quedan fijadas a commits completos, con versión,
runtime y URL de metadatos en `.github/actions-lock.json`. Un control offline
rechaza referencias mutables, acciones sin revisar, diferencias frente al
registro y entradas sin uso. Se ejecuta en el contrato de release y al preparar
un plan manual. Se añaden seis pruebas con casos de rechazo de referencias y
metadatos; el conjunto de herramientas pasa de 87 a 93 pruebas.

El contrato de release también descarga los dos planes de ejemplo que acaba de
subir y compara sus bytes. Comprueba la compatibilidad de carga y descarga sin
aplicar manifiestos ni abrir un entorno de despliegue. Las notas de revisión y
el procedimiento para actualizar acciones están en `.github/ACTIONS.md`.

Se conservan los jobs, matrices de proveedores, auditorías, categorías SARIF,
protecciones para forks, permisos, comprobaciones de la fuente exacta y gates
de publicación. El despliegue sigue siendo manual, con `apply` falso por defecto
y sus confirmaciones anteriores. Las credenciales de checkout usan la gestión
del upstream revisado; no se habilita un checkout inseguro.

No cambia código de frontend o backend, modelos, migraciones, dependencias de
la aplicación ni reglas USD/VES/BCV. No requiere cambios de base de datos local.
La validación final debe constar en el CI de la fuente exacta y en sus artefactos
antes de integrar. No se ejecuta un despliegue de aplicación en esta entrega.

Continúan pendientes la aceptación operativa, pruebas con volumen y hardware
representativos, infraestructura/dominio/TLS/staging y homologaciones externas.
