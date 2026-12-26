# Ensayo sostenido de capacidad local

Referencia indicada por el usuario: **50 repartidores simultáneos** y **p95 máximo
1.000 ms**. La duración de **15 minutos continuos también fue confirmada por el usuario**. El archivo único `frontend/src/data/capacity-reference.json` conserva
la procedencia de cada decisión. La tarjeta del centro de aceptación muestra esos
valores sin alterar resultados, permisos o los 22/35 criterios verificados.

## Alcance verificable

El laboratorio crea cincuenta identidades de prueba distintas y cuatro documentos
aprobados por repartidor, con archivos físicos. Cada ronda realiza GPS, consulta
de perfil y órdenes propias. Se comprueban identidades y el rechazo de órdenes
ajenas. La cadencia técnica de GPS se mantiene en quince segundos.

El mismo conjunto de cincuenta cuentas permanece durante todo el ensayo. Las
sesiones se renuevan mediante `/auth/refresh` y se comprueba su identidad mediante
`/auth/me`; se distribuyen tres renovaciones por intervalo, respetando el límite
compartido de autenticación. No se amplía la vigencia de los tokens ni se cambian
las protecciones del backend. El arranque usa credenciales de fixtures exclusivas
del laboratorio, no contraseñas de personas reales ni inicios de sesión masivos.

La referencia se compara contra el percentil de rango más próximo de **todas las
muestras de cada tipo de petición**, incluidas renovación e identidad. Se informa
además p95 global y peor p95 por ronda; una ráfaga lenta no se borra ni se confunde
con el percentil completo. No se descarta la primera ronda. Con quince minutos se
esperan 61 rondas, 9.150 peticiones GPS/perfil/órdenes y 200 peticiones de
mantenimiento de sesiones. Las comprobaciones iniciales de identidad/propiedad se
registran fuera del intervalo de medición.

Este alcance no incluye toda la mezcla del negocio: faltan escrituras operativas,
procesos en segundo plano y carga representativa acordada. Tampoco prueba el
servidor definitivo ni certifica autenticidad de un archivo presentado manualmente.

## Ejecutar conservando datos

Usa solo el laboratorio marcado y datos sintéticos de PRUEBAS_LOCALES.md. Conserva
cambios locales y credenciales; no uses estos comandos contra producción.

```bash
python scripts/local_test.py init
python scripts/local_test.py up
mkdir .delivery360-testing/benchmarks
python scripts/business_capacity.py run --output-dir .delivery360-testing/benchmarks/ronda-nueva --revision SHA_COMPLETO --wait-request-window
```

El directorio padre debe existir y la salida debe ser nueva. Se conserva evidencia
parcial si falla una medición; no se sobrescribe una ronda anterior. No hay reintento
automático de peticiones, suplantación de IP ni ampliación de cuotas. Al finalizar
se eliminan únicamente los registros/documentos de esa fixture y se comparan los
datos y archivos originales.

## Revisar una medición de forma independiente

Obtén la imagen API real desde el laboratorio conservado:

```bash
python -c "from scripts.recovery import Recovery; from scripts.local_read_benchmark import verify_target; print(verify_target(Recovery()))"
python scripts/business_capacity.py review .delivery360-testing/benchmarks/ronda-nueva --expected-revision SHA_COMPLETO --expected-image sha256:DIGEST_API --output .delivery360-testing/benchmarks/revision-nueva.json
```

La revisión exige revisión Git e imagen esperadas, referencia actual idéntica,
manifest y hashes de todos los archivos, cincuenta muestras distintas por operación,
rondas completas, cadencia, mantenimiento de sesiones, duración y limpieza. Recalcula
los percentiles; no confía en totales resumidos del archivo. Rechaza vínculos,
archivos extra, duplicados, rutas externas, números no finitos y datos incompletos.
Cada archivo sigue acotado; el paquete completo tiene límite explícito de32MiB.
Los lectores antiguos mantienen su límite habitual de2MiB y ensayos de300segundos.

`functional_checks_verified: true` indica una medición estructural y funcionalmente
válida. `reference_met` indica si cumple el segundo de referencia; puede ser falso
sin invalidar la utilidad de la medición. Para exigir esa referencia en una revisión,
añade `--require-reference`: un incumplimiento devuelve un código de salida de error,
conservando el informe. Nunca convierte el ensayo en certificado productivo.

El CI ejecuta este laboratorio separado y en paralelo con las pruebas anteriores.
Su trabajo obligatorio comprueba la validez de la medición y publica expresamente
cada incumplimiento; no oculta un p95 superior a1.000ms ni relaja el umbral local
anterior. El resumen y el informe distinguen referencia cumplida de capacidad
productiva sin verificar. Antes de producción hay que completar la mezcla acordada,
repetirla en el servidor definitivo y exigir los objetivos aceptados por negocio.

Conserva los paquetes privados: las muestras excluyen tokens, contraseñas y GPS,
pero los manifiestos de conservación pueden contener rutas de documentos de prueba.
No uses datos personales ni subas paquetes reales a Git. El resumen de revisión no
incluye esas rutas ni identidades. La preparación permanece en22/35(63%): el ensayo
no concede aceptación humana ni cierra automáticamente R3/R4.

El ejecutor prepara únicamente el directorio `uploads/documents` si falta en un
laboratorio recién creado, tras comprobar entorno y marcador de base de datos.
La preparación ocurre antes de las huellas de conservación; no adopta vínculos ni
archivos, conserva el directorio y todos sus contenidos existentes y deja el volumen
preparado al finalizar. No modifica datos de producción ni reduce las guardas.

La primera medición completa de esta entrega queda conservada: GPS1.001,84ms,
perfil557,268ms, órdenes398,238ms y global918,804ms. La referencia estricta por
operación no se cumplió y no se descarta ese resultado. Se elimina una carga
automática innecesaria de vehículo en heartbeat y se repite la medición completa;
no se cambia el umbral, la duración ni la cadencia para aprobarla.
