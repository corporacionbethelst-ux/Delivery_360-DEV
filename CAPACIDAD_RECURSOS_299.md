# Recursos durante el ensayo de capacidad

Ejecuta en Linux/WSL y solamente en el laboratorio marcado de PRUEBAS_LOCALES.md.
No se usa contra producción ni modifica su configuración. Prepara un directorio
nuevo y conserva archivos/credenciales existentes:

```bash
mkdir .delivery360-testing/benchmarks/ronda299
python scripts/capacity_resources.py run --output-dir .delivery360-testing/benchmarks/ronda299/bundle --resources-out .delivery360-testing/benchmarks/ronda299/resources.json --revision SHA_COMPLETO --wait-request-window
```

Se ejecuta una sola vez el driver de business_capacity.py sin modificar sus
50cuentas,15minutos,cadenciaGPS15segundos,renovación600segundos ni umbral1000ms.
El muestreo independiente usa docker stats y SELECT agregados de pg_stat_database
cada17segundos (sin alinear la observación a los15segundos de GPS); tiene comandos acotados a8segundos y salidas privadas exclusivas.
Antes verifica entorno/instancia y etiquetas de los tres contenedores. No toma
consultas ni parámetros de pg_stat_activity ni habilita DEBUG/SQLecho.

La ventana de recursos comienza con el driver e incluye su preparación, espera y
limpieza. CPU se expresa por núcleo según Docker (100%=un núcleo); RSS del driver
incluye importaciones/observador. Los picos no equivalen a carga sostenida exclusiva.
El contador de conexiones incluye la consulta del observador. Las observaciones
se conservan aunque falle el driver y no se inventan ceros cuando falta una muestra.

Obtén la imagen API esperada independientemente del laboratorio conservado:

```bash
python -c "from scripts.recovery import Recovery; from scripts.local_read_benchmark import verify_target; print(verify_target(Recovery()))"
python scripts/business_capacity.py review .delivery360-testing/benchmarks/ronda299/bundle --expected-revision SHA_COMPLETO --expected-image sha256:DIGEST_API --output .delivery360-testing/benchmarks/ronda299/review.json
python scripts/capacity_resources.py review .delivery360-testing/benchmarks/ronda299/resources.json --expected-revision SHA_COMPLETO --expected-image sha256:DIGEST_API --output .delivery360-testing/benchmarks/ronda299/resource-review.json
```

Cada revisión recomputa sus cifras y comprueba fuente/imagen esperadas, tiempos,
campos, límites y conservación. El resultado de latencia sigue separado de la
validez funcional: referencia_met puede ser false. --require-reference del revisor
de capacidad permite exigir el segundo conservando el resultado. Nunca se acredita
producción, aceptación humana o autenticidad de un informe por checksum solamente.
Las pruebas previas permanecen obligatorias. Falta mezcla completa de escrituras,
workers y sesiones y repetir sobre hardware definitivo para cerrarR3/R4.
