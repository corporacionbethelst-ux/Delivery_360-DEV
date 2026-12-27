# Verificación de las lecturas acotadas

Mantener 50 cuentas simultáneas, 900 segundos, p95 máximo de 1.000 ms y todas
las muestras iniciales. No cambiar cuotas, cadencia ni duración de sesiones.

En una base SQLite real con un vehículo asignado y propietario, las pruebas
de lectura observan estas reducciones, sin contar la autenticación:

| Lectura | Código 300 | Código 301 |
|---|---:|---:|
| Perfil propio con vehículo y propietario | 2 | 1 |
| Página de órdenes propias del ensayo | 6 | 2 |
| Lista propia de órdenes | 6 | 2 |
| Lista propia con filtro explícito de propietario | 9 | 3 |
| Lista administrativa de órdenes | 3 | 1 |
| Resumen diario propio | 4 | 2 |

La cantidad depende de las relaciones presentes; no es una equivalencia con
milisegundos. Las pruebas incluyen también perfiles sin vehículo o sin dueño,
otro repartidor, alcance administrativo, dinero exacto y lecturas sin escrituras.

La lectura de perfil selecciona 21 campos del repartidor y nueve del vehículo.
No solicita conversión `ST_AsEWKB` de la geometría ni metadata o saldos que esa
respuesta no utiliza. El usuario autenticado conserva su carga completa y fresca.

PostgreSQL comprueba el HTTP real de perfiles y listas con JWT, incluyendo
cuenta activa y estado del repartidor. Las consultas de autenticación siguen
presentes y se cuentan por separado. El entorno PostgreSQL exige una URL
explícita `TEST_DATABASE_URL` hacia una base `test_*` y usa esquemas desechables.

La revisión del ensayo debe vincular fuente, imagen, perfil, hashes, 50 cuentas,
61 rondas y 9.350 solicitudes. Se conservan todas las observaciones, incluso si
una medición posterior incumple el segundo. Se verifican los datos originales,
documentos y limpieza. Ningún ensayo aislado cierra la capacidad productiva.
