# Pruebas de la entrega 206

Usar únicamente una zona descartable del laboratorio, con Gerente o Superadmin.
No experimentar con zonas ni solicitudes operativas.

1. Ante una eliminación incierta, conservar la clave. No debe haber otro POST ni
   consulta de comprobante sin una acción explícita.
2. Consultar comprobante: un resultado completo confirma; 404 mantiene el pendiente
   y permite Revisar reenvío con la misma clave. Un error o una contradicción no
   deben ofrecer ese reenvío.
3. Revisar la identidad y el aviso: confirmar puede ejecutar la eliminación si
   todavía no ocurrió. Preparar la revisión no hace HTTP. Cancelarla no envía
   nada y conserva el diario.
4. Confirmar conscientemente el reenvío: el POST debe usar la misma cuenta, zona,
   clave y revisión. Un doble clic solo produce un intento adicional. No se genera
   otra clave. Solo un comprobante completo de esa identidad permite confirmar.
5. Simular un error del reenvío: se conserva el diario y se retira la oferta hasta
   otra consulta. 401/403 ocultan datos privados sin borrar el pendiente.
6. Con fixtures sintéticos, cambiar o retirar el diario después de revisar y antes
   de confirmar: no debe enviarse otro POST ni reemplazarse el registro.
7. Recargar con un diario válido: restaurar la identidad no hace POST y exige otra
   consulta antes de ofrecer la revisión. Probar también cambios de cuenta, rol,
   credenciales y desmontaje durante una respuesta tardía.

La automatización nueva usa Chromium a 320/390 px y APIs interceptadas. Registra
cada POST y GET y verifica los diarios antes de los reenvíos. Los ensayos de
PostgreSQL y del laboratorio con API real permanecen separados. La interfaz
mantiene modales centrales, controles visibles y avisos informativos existentes.
