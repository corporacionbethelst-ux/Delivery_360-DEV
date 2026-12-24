# Entrega 241: identidad histórica de registros de vehículos

Migración aditiva con actor/clave como identidad y vehículo único, contenido original y huella. No modifica vehículos anteriores. El registro es inmutable (UPDATE/DELETE/TRUNCATE bloqueados); el downgrade destructivo se rechaza. UUID históricos sin FK de borrado: conserva el comprobante después de eliminar un vehículo o una cuenta, sin resucitarlos ni modificar la eliminación anterior. Se debe aplicar la migración antes de habilitar la ruta nueva.
