# Entrega 304: revisión de la evidencia de capacidad

La publicación de la 303 se verificó en main `488008f909a38524decca6595793a2ca89ce4327`, pipeline 52132561405: 19 trabajos aprobados, dos artefactos con hashes comprobados, digests de los constructores e inventarios AMD64/ARM64 conformes a sus locks. El código original y sus respaldos se conservan.

El verificador de carga combinada añade `--public-output`: exporta `public-summary.json` después de revisar el ensayo completo. La proyección contiene revisión, carga, p95 de toda la ejecución (incluidas renovación y verificación de sesión), peor ráfaga, conservación declarada y recursos agregados. Omite cuentas, OTP, notas, identificadores de órdenes, tokens y trazas. El archivo no se autentica por descargarlo. Un incumplimiento válido conserva el resumen y el código de salida de rechazo; no permite publicar una carga que no alcance el objetivo. El destino adicional no puede reemplazar el informe completo ni ubicarse dentro de las mediciones originales.

La página `/manager/admin/review` permite a Gerente y Superadmin seleccionar ese resumen y contrastarlo con un SHA conocido. Rechaza archivos mayores de 64 KiB, JSON ambiguo, números no finitos, campos extra, cargas parciales, revisiones ajenas y contradicciones entre latencias y resultado declarado. Un ensayo completo que incumple el objetivo se muestra con su resultado desfavorable, conservando la diferencia entre p95 global y peor ráfaga.

El panel conserva el arte visual del sistema, con tarjetas de métricas y avisos de alcance. Los errores y la retirada de datos usan modales centrales; la descarga usa una notificación informativa inferior derecha. Reemplazar el archivo o el SHA retira el resultado anterior. Una lectura tardía no puede sobrescribir otra selección ni reaparecer después de retirarla o cambiar de sesión. Los datos se mantienen solo en memoria de la pestaña y se descargan exclusivamente por acción del responsable.

Las pruebas mantienen los recorridos anteriores y añaden revisión, descarga, incumplimiento visible, rechazo de datos privados y revisión ajena. Las entradas de estas pruebas de interfaz son agregados sintéticos explícitos, incluso cuando la sesión y la API son reales. La medición real permanece en el artefacto independiente `business-worker-capacity`; su resumen se valida aparte contra los datos originales.

No se modifican el backend de negocio, sus esquemas, los locks, los acuerdos JSON, el ritmo de carga, las cuotas ni los presupuestos de CI. El trabajo existente de carga añade únicamente la exportación del resumen.

La preparación productiva permanece en **23/35 (66%)**, con **12 criterios pendientes**. Capacidad: **3/4 (75%)**. Revisar un agregado no sustituye la aceptación humana, la carga sobre el servidor definitivo ni la homologación de proveedores.
