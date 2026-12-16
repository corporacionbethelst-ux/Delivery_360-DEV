# Credenciales de preparación y duración de las pruebas

La contraseña fija de la cuenta test_user se convierte con el auxiliar real de
seguridad una vez por sesión pytest, en seeded_user_password_hash. Cada test_user
sigue creando su propia fila en su propia base SQLite; no se comparten usuarios,
sesiones SQL, roles, tokens o cambios de contraseña entre pruebas.

Se comparte únicamente la cadena bcrypt de la credencial fija de preparación.
Las operaciones bajo prueba conservan sus funciones reales, el salt aleatorio y
el costo de bcrypt configurado. No se introduce caché en app ni se cambia su
configuración. Las cuentas creadas por endpoints, recuperaciones y cambios de
contraseña siguen calculándose durante su operación, con sus controles de pool.

No uses la fixture para sustituir un cálculo bajo prueba ni para cuentas de
producción. Si una prueba necesita comprobar salts distintos, debe invocar la
función de hashing real con sus propios datos, como antes. Las pruebas de login
siguen verificando la credencial contra el hash almacenado; una credencial de
preparación equivocada debe hacerlas fallar.

La medición local compara los mismos 31 casos y registra llamadas y tiempo de
preparación sin imprimir contraseñas ni hashes. Resultado:29 cálculos frente a 1;
6,84 s frente a 0,25 s en hashing y 9,54 s frente a3,04 s de pared. No extrapoles ese
porcentaje a toda la suite ni a usuarios reales. El CI completo conserva 4.615
casos recogidos, con las dos omisiones opcionales anteriores, y muestra las 20
fases más lentas mediante --durations=20 para orientar el trabajo siguiente.

No se fragmenta la suite ni se cambia su orden: se conservan las regresiones que
dependen del ciclo de eventos, así como los controles tempranos, PostgreSQL real,
Redis, cancelación, sobrecarga, revocación y cobertura.
