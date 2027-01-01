# Plan de fases para preparación productiva

Base: entrega 320, 23/35 criterios verificados (66%), doce pendientes.
Este plan agrupa trabajo y evidencia; no crea criterios ni certifica producción.
El catálogo vigente sigue en frontend/src/data/production-acceptance.json.

| Fase | Alcance y criterios que deben cerrar los responsables | Meta acumulada condicionada |
|---|---|---:|
| 1. Operación e interfaz | operations.acceptance y frontend.devices: cinco recorridos de operación y cinco de interfaz, correcciones y aceptación en los dispositivos habituales | 25/35, 71% |
| 2. Finanzas USD/VES | finance.acceptance: cinco recorridos de BCV, efectivo, transferencia/pago móvil, devoluciones y conciliación | 26/35, 74% |
| 3. Infraestructura y seguridad | infrastructure.server-domain, infrastructure.tls-secrets, infrastructure.staging y security.production-review | 30/35, 86% |
| 4. Monitoreo y capacidad definitiva | infrastructure.monitoring y capacity.target-hardware | 32/35, 91% |
| 5. Copias y recuperación | recovery.production-drill: RPO/RTO acordados y restauración medida en infraestructura definitiva | 33/35, 94% |
| 6. Proveedores habilitados | providers.scope-config y providers.homologation: solo los canales aprobados por negocio | 35/35, 100% |

Las metas suponen cerrados los criterios anteriores con evidencia y aprobación
responsable. Terminar código o declarar casos conformes no eleva esos porcentajes.
Una fase puede agrupar mejoras relacionadas en un PR con commits revisables.
Las pruebas dirigidas acompañan el desarrollo y la regresión completa condiciona
su integración. Los errores se corrigen antes de pasar al cierre de la fase.

Cada cierre registra alcance, SHA probado, CI, publicación previa, merge real,
evidencia automatizada, incidencias y aceptación humana pendiente o recibida.
El control técnico y la aceptación responsable se informan por separado.

La referencia de capacidad permanece: 50 repartidores simultáneos, 900 s,
15 órdenes y 30 tareas SLA con worker; p95 global por endpoint <= 1000 ms.
Debe repetirse sobre el servidor final; no acredita cada intervalo.
No se cambian cuotas o umbrales para obtener una aprobación.

Se mantienen base USD y conversión VES con BCV, efectivo y transferencia/pago
móvil con verificación manual, devoluciones en moneda y tasa originales.
La conciliación bancaria automática solo se abordará si se habilita y contrata.

Fase 1: ver FASE_1_OPERACION_INTERFAZ.md y AVANCE_FASE_1.md.
Cloud no pudo utilizarse al preparar este bloque; no se escribe sobre el checkout
local ni sus respaldos. El cierre del PR registra las verificaciones disponibles.

## Control técnico de fases 1 y 2

Fase 1: PR #495 integrado en main, con CI fuente y publicación de imágenes
verificados antes de la integración de fase 2. Sus dos criterios humanos
siguen pendientes de aceptación en los dispositivos habituales.

Fase 2: PR #496 agrupa recuperación financiera, libro por caja/cuenta y
control de los cinco casos de finanzas. El cierre del PR registra el SHA,
CI y merge efectivos. finance.acceptance sigue pendiente de administración.

Base vigente: 23/35 (66%). Aceptar solo finanzas llevaría a 24/35 (69%);
aceptar conjuntamente operación, interfaz y finanzas llevaría a 26/35 (74%).
Estas cifras son metas condicionadas, no avances concedidos por código.

## Fase 3: preparación y dependencias externas

El bloque técnico refuerza el workflow manual existente: integridad del plan,
contexto fijado, credenciales temporales privadas, contraste de revisión/digests
observados y frontera HTTPS sin redirecciones. Ver FASE_3_INFRAESTRUCTURA.md y
AVANCE_FASE_3.md; el cierre del PR registra resultados e integración efectivos.

El usuario confirmó que no dispone de servidor ni dominio. No se despliega
infraestructura ni se cierran sus cuatro criterios: server-domain, tls-secrets,
staging y security.production-review. La base se mantiene en 23/35 (66%).
Aceptar solo esos cuatro llevaría a 27/35 (77%); con las aceptaciones pendientes
de fases 1 y 2 se alcanzaría la meta acumulada 30/35 (86%).

## Fase 4: observación privada y evidencia de recursos

El bloque técnico prepara métricas por proceso de los endpoints del ensayo,
reglas probadas por promtool, recolección real acotada e informes de memoria.
Ver FASE_4_MONITOREO_CAPACIDAD.md y AVANCE_FASE_4.md. Se conserva íntegro el ensayo
de 50 repartidores/900 s, 15 ciclos y 30 tareas SLA con p95 <= 1000 ms.

El usuario aún no tiene servidor/dominio. infrastructure.monitoring y
capacity.target-hardware requieren destinos reales y pruebas en el hardware
definitivo; siguen 0/2 cierres. La base es 23/35 (66%).
Cerrar solo esos dos llevaría a 25/35 (71%); con los cierres previos del plan,
se alcanzaría la meta acumulada 32/35 (91%). No son porcentajes concedidos por CI.


## Fase 5: validación de copias y preparación del ejercicio

El bloque técnico valida la instantánea de bytes consumidos, prueba siete fallos
en copias temporales y revisa antigüedad desde captura UTC con duración monotónica.
Conserva la compatibilidad de los backups anteriores y el ensayo completo de
restauración. Ver FASE_5_COPIAS_RECUPERACION.md y AVANCE_FASE_5.md.

Se solicitan RPO/RTO explícitos; el límite local previo de 600 segundos no los
sustituye. Sin servidor ni dominio, recovery.production-drill sigue 0/1. La base
permanece 23/35 (66%). Cerrar solo ese criterio llevaría a 24/35 (69%); con los
cierres anteriores del plan, a 33/35 (94%), siempre con evidencia responsable.


## Fase 6: contratos de proveedores y alcance propuesto

El bloque técnico refuerza la aceptación explícita de FCM/Twilio/SMTP, preserva
aceptaciones parciales y separa acuse de mensaje de fallos de limpieza. Añade
revisión offline del diagnóstico e inspección real de permisos en el laboratorio,
sin activar canales ni enviar a destinatarios externos. Ver FASE_6_PROVEEDORES.md
y AVANCE_FASE_6.md; el cierre del PR registra pruebas y merge efectivos.

Se solicita elegir canales/proveedor SMTP. Los criterios providers.scope-config
y providers.homologation siguen 0/2 hasta configuración y ensayos autorizados
en destino. La base permanece 23/35 (66%). Cerrar solo estos dos llevaría a 25/35
(71%); con todos los cierres previos del plan se llegaría a 35/35 (100%).
Los seis bloques técnicos no sustituyen las doce aceptaciones externas pendientes.


## Fase 7: consolidación del cierre de aceptación

Este bloque transversal organiza los doce pendientes de las seis fases
originales. Añade panel por responsable/evidencia, filtros, navegación a los
quince casos y plan Markdown sin observaciones ni cuentas; la revisión offline
coteja hash/revisión y conserva las reglas de privacidad y no aprobación.
Los límites UTF-16 de declaraciones coinciden entre navegador y Python.

Ver FASE_7_CIERRE_ACEPTACION.md y AVANCE_FASE_7.md. Se mantienen **23/35 (66%)**
y doce criterios externos: tres revisiones locales y nueve de entorno o
proveedores. El usuario confirmó que aún no dispone de servidor ni dominio.
La integración de código no sustituye aceptación, instalación ni homologación.


## Fase 8: cobertura explícita de aceptación local

El plan de objetivos identifica equipos, navegadores y roles ausentes para los
tres criterios locales. Mantiene incidencias fuera del plan y los quince casos
de cada original. La revisión offline coteja hashes del plan/informes y coincide
con los resúmenes del navegador. La frontera privada y sus tareas exigen cuenta
activa y retiran portales y callbacks obsoletos al desactivarla.

Ver FASE_8_COBERTURA_LOCAL.md y AVANCE_FASE_8.md. Continúan **23/35 (66%)** y doce
criterios pendientes: la cobertura declarada prepara revisión responsable,
sin otorgar aceptación humana ni acreditar infraestructura o proveedores.


## Fase 9: comparación de nuevas pruebas sin borrar incidencias

La comparación de rondas anterior/posterior conserva referencias de bytes,
revisiones esperadas y los quince casos. Expone correcciones declaradas,
regresiones y casos sin repetir, con validación de contexto y cronología.
No reemplaza la matriz ni autentica declaraciones. El CI cancela únicamente
ejecuciones obsoletas del mismo PR; las publicaciones conservan grupos propios.

Ver FASE_9_CORRECCIONES_ACEPTACION.md y AVANCE_FASE_9.md. Permanecen **23/35 (66%)**
y doce criterios pendientes; los tres cierres locales requieren responsables,
y los otros nueve requieren entorno/proveedores y evidencia real.


## Fase 10: lecturas retirables en órdenes

Gerencia, Operador y Repartidor comparten cancelación de transporte, plazo total
y recuperación explícita. La exportación conserva su consulta confirmada y
valida vigencia antes del clic; los callbacks anteriores no liberan trabajo nuevo.
Los recorridos existentes prueban el control en móvil, el plazo y la retirada.

Ver FASE_10_LECTURAS_ORDENES.md y AVANCE_FASE_10.md. Continúan **23/35 (66%)**:
tres aceptaciones locales y nueve criterios de entorno/proveedores pendientes.
El cierre del PR registra CI, publicación previa, fuente y merge comprobados.


## Fase 11: pausas solicitadas por la API

Las respuestas tempranas del limitador reciben CORS y cabeceras de seguridad,
sin cambiar cuotas u orígenes. Órdenes y exportaciones de las tres áreas observan
Retry-After/Date válidos, con contador monotónico y recuperación explícita.
Caducar la pausa no inicia consultas ni descargas. Se conservan lecturas cancelables.

Ver FASE_11_PAUSAS_CONSULTA.md y AVANCE_FASE_11.md. Continúan **23/35 (66%)**,
tres aceptaciones locales y nueve verificaciones de entorno/proveedores pendientes.
El cierre del PR registra CI, publicación previa, fuente y merge efectivos.
