# Entrega 306: configuración de runtime antes del despliegue

La base es la entrega 305, PR #479, integrada en main
`e4216d4f666fb49d9cacdaece109f5ed833479c2`. Su publicación se contrasta en el
pipeline 52186387778 antes de integrar esta entrega. El CI del PR de la 305 había
aprobado 16 controles, 5038 pruebas backend, 5795 frontend y 735 de herramientas.

El preflight deja de aceptar los valores de runtime solo por estar presentes.
Comprueba estructura, base64 y UTF-8 acotados, URLs PostgreSQL/Redis soportadas y
la política existente de autenticación. Un `data: null` produce ahora un rechazo
controlado. Los errores del CLI usan códigos fijos y no incluyen credenciales,
URLs privadas ni trazas. Los fallos detienen el flujo antes de consultar TLS/PVC
y antes de cualquier apply.

La política de autenticación se extrae a un módulo sin efectos secundarios que
comparten la API y el verificador. Conserva los algoritmos admitidos, los mínimos
de clave de producción, el rechazo del secreto de ejemplo y las duraciones
positivas. La API mantiene su comportamiento de desarrollo. Ambos despliegues
requieren la política de producción en el preflight.

Se comprueban PostgreSQL asíncrono y su URL heredada normalizada, Redis/Redis TLS,
IPv6, credenciales escapadas y la URL síncrona opcional. Las opciones de drivers,
la existencia de los servicios, permisos y credenciales se verifican aparte; el
preflight no realiza solicitudes de red. Los campos adicionales de proveedores
no se consumen ni se alteran.

Las pruebas usan datos sintéticos y un kubectl aislado que solo permite lecturas.
Ejecutan el CLI real desde otra carpeta, comprueban TLS válido con CA efímera y
demuestran que no se carga un `.env` ajeno ni se inicia la aplicación. También
cubren errores de estructura/codificación, formatos y límites, URL inválida,
política de autenticación y salida sin valores privados. Se conservan las pruebas
TLS y los recorridos de negocio anteriores.

No se ejecuta un despliegue real ni se cambian las cargas, locks, presupuestos de
CI, tasas, modelo monetario o frontend. La preparación productiva sigue siendo
**23/35 (66%)**, con 12 criterios pendientes de responsables, entorno definitivo
y proveedores. Este refuerzo no sustituye esas verificaciones reales.
