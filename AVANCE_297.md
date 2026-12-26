# Avance después de la entrega 297

Se habilita correo local privado para recibir el OTP sin proveedores externos y
se añade ayuda modal, pruebas TLS/autenticación, conservación de estado y auditoría
de la dependencia. Ver ENTREGA_297.md y CORREO_LOCAL_297.md.

Preparación productiva verificable: **22/35 criterios (63%)**, **13 pendientes**.
El nuevo canal permite continuar la ronda local; la aceptación responsable y la
configuración del entorno definitivo siguen siendo necesarias.

| Frente | Cerrados | Avance | Falta cerrar |
| --- | --- | --- | --- |
| Operación | 3/4 | 75% | Aceptación de responsables |
| Frontend | 3/4 | 75% | Pruebas en dispositivos y navegadores habituales |
| Finanzas USD/VES | 3/4 | 75% | Aceptación administrativa y conciliación real |
| Seguridad | 3/4 | 75% | Secretos, TLS y configuración productiva |
| CI y procedimiento de publicación | 4/4 | 100% | Verificar cada publicación nueva por separado |
| Copias y recuperación | 2/3 | 67% | Ensayo definitivo y acuerdos RPO/RTO |
| Rendimiento y capacidad | 2/4 | 50% | SLO/carga representativa y servidor final |
| Infraestructura productiva | 1/5 | 20% | Servidor, dominio, staging, secretos y monitoreo |
| Proveedores habilitados | 1/3 | 33% | Configuración y homologación real |

La aceptación real de operación, dispositivos y finanzas permitiría 25/35 (71%).
Es un objetivo condicionado a los quince casos y su revisión humana. El buzón de
pruebas y las verificaciones automáticas no homologan correo ni bancos productivos.
