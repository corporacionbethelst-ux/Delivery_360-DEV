# Entrega 296: validación funcional guiada y retirada de sesión

El centro de aceptación local incorpora un recorrido prioritario para referencia
BCV, creación, asignación, entrega con OTP, cobros y conciliación. Los botones
restauran el filtro completo y enfocan el caso existente sin cambiar su resultado.
Los ocho estados se derivan de las mismas declaraciones; se conservan los quince
casos, el formato del informe y la identidad de cuenta, revisión y dispositivo.

La guía exige dos órdenes distintas: A para entregar y B cancelada o fallida con
un cobro verificado para devolver. Explica la verificación independiente de pago
móvil/transferencias y la conservación de moneda y tasa del cobro original. No
automatiza bancos ni recoge referencias, códigos o datos de clientes. Los campos
existentes son libres: el responsable debe mantenerlos libres de datos privados.

Un ensayo de navegador detectó que retirar el token de otra pestaña podía dejar
visible el centro vacío. Se reutiliza la expiración de sesión existente cuando
faltan credenciales en eventos storage, foco o vuelta a primer plano, retirando
la vista privada y su exportación. No cambia permisos ni política del backend.

Se añaden comprobaciones unitarias, un recorrido de producción de 32 controles
en dos roles y dos anchos, y el mismo recorrido con cuentas reales del laboratorio:
33 controles, cuatro informes parciales y comparación de las 30 tablas protegidas.
El CI conserva todos sus pasos y escenarios anteriores; los resultados efectivos
se comprueban antes de integrar. Las capturas automáticas no acreditan aceptación
humana. La compilación y el primer intento fallido se conservan fuera del código.

Ver VALIDACION_FUNCIONAL_296.md para realizar la ronda y AVANCE_296.md para los
cierres pendientes. Sin cambios de API, modelos, migraciones o dependencias.
La publicación 295 debe verificarse antes de aplicar; la publicación de imágenes
296 se controla separadamente después de integrar. Preparación: 22/35 (63%).
