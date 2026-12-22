# Verificación de la entrega 208

- Treinta y dos contratos nuevos de lectura explícita, roles, importes originales,
  validación, privacidad, sesiones, respuestas tardías, navegación y conservación
  de recordatorios. Los 31 contratos anteriores del formulario se conservan.
- Suite frontend de4.977 pruebas/215 suites, tipos y compilación;497 herramientas.
- Dieciocho recorridos sintéticos a 320/390 px con 16 GET explícitos y cero POST:
  Superadmin, Gerente, Operador,404,403, precio contradictorio, clave inválida,
  recordatorio pendiente y nonce antiguo. Las APIs están interceptadas.
- Todos los recorridos y comandos de CI anteriores permanecen; producción
  añade un grupo para452 comprobaciones/37 grupos si se conservan las 434 previas.
- Nuevo escenario nativo junto al ensayo anterior de precios: el propietario
  consulta por GET el comprobante original 0,50 USD de una orden cuyo precio real
  ya es 0,70 USD. Dos vistas móviles conservan el recordatorio, otra cuenta recibe
  404 y todas las tablas protegidas conservan sus hashes. No añade fixtures,
  reenvíos o escrituras de negocio. Es obligatorio aprobarlo en CI.
- Resumen CI ampliado a 31 escenarios sin convertir omisiones o fallos en éxitos.
  La restauración y los 30 recorridos reales anteriores siguen ejecutándose.
- Antes de fusionar se cotejan artefactos, identidades y revisión completa,
  capturas actuales, CI, fuente local/GitHub y publicación207. La comprobación
  independiente de main debe conservar el mismo árbol de la fuente aprobada.

No se reinterpreta una consulta como pago o estado actual, no se prueba carga
productiva definitiva y no se sustituye la aceptación del negocio. Los resultados
finales y los enlaces al CI se documentan en el PR antes de integrar.
