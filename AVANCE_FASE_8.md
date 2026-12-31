# Avance de fase 8

Bloque técnico: cobertura explícita por criterio/equipo/navegador/rol, detección
de evidencia ausente e incidencias fuera del plan, revisión offline por hashes
y retirada de evidencias locales al desactivar la cuenta. El PR registra fuente final,
CI, publicación previa e integración efectivas.

| Frente | Verificado | Avance | Pendiente |
|---|---:|---:|---:|
| Operación | 3/4 | 75% | 25% |
| Frontend | 3/4 | 75% | 25% |
| Finanzas USD/VES | 3/4 | 75% | 25% |
| Seguridad | 3/4 | 75% | 25% |
| CI y publicación verificable | 4/4 | 100% | 0% |
| Copias y recuperación | 2/3 | 67% | 33% |
| Rendimiento y capacidad | 3/4 | 75% | 25% |
| Infraestructura productiva | 1/5 | 20% | 80% |
| Proveedores habilitados | 1/3 | 33% | 67% |

Preparación productiva verificada: **23/35 (66%)**, doce criterios pendientes.
Esta fase no acredita cierres externos ni crea criterios nuevos.

| Cierre requerido | Cantidad | Próxima evidencia |
|---|---:|---|
| Aceptación local de operación, interfaz y finanzas | 3 | Definir equipos/roles esperados, completar los quince recorridos y revisión de responsables |
| Infraestructura y seguridad | 4 | Servidor/dominio, TLS/secretos, staging y revisión productiva |
| Monitoreo y capacidad definitiva | 2 | Alertas recibidas y carga representativa sobre hardware final |
| Recuperación | 1 | RPO/RTO acordados y restauración medida en infraestructura definitiva |
| Proveedores habilitados | 2 | Canales aprobados, configuración y homologación en destino |

Aceptar los tres criterios locales con evidencia llevaría a **26/35 (74%)**.
Es una meta condicionada, no el resultado de importar un plan o aprobar CI.
Siguen pendientes servidor/dominio, RPO/RTO y decisiones de canales/SMTP.

Ver FASE_8_COBERTURA_LOCAL.md y PLAN_FASES_PRODUCCION.md.
