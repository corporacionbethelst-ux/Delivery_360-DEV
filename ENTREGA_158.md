# Entrega 158 — Validación de fechas fuera del rango UTC

Los filtros de `/api/v1/audit` y `/api/v1/audit/export` convierten fechas con
desplazamiento horario a UTC. Un valor cercano al inicio del año1 o al final
del año9999 puede tener sintaxis válida pero desbordar el rango de datetime al
convertirse. Antes escapaba como una excepción interna; ahora responde HTTP400
con el campo inválido, igual que las demás fechas no admitidas.

El rechazo ocurre antes de consultar la base o construir el CSV. No se recorta
la fecha ni se devuelve un archivo parcial. Los instantes que sí convierten a
los límites exactos de datetime siguen aceptándose; tampoco cambian las fechas
normales, los días de Caracas, los permisos o los límites de exportación.

Las pruebas cubren ambos extremos, ambos filtros y las dos rutas, comprueban
que no se ejecuta SQL y conservan los instantes límite válidos. No hay cambios
de frontend, esquema, dependencias, dinero, OTP o despliegue.
