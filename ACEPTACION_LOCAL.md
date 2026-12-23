# Aceptación local de Delivery360

La preparación productiva conserva **22/35 criterios (63%)**. Este centro permite
reunir resultados de los responsables para revisar tres criterios concretos:
aceptación operativa, dispositivos habituales y aceptación financiera. Los otros
diez necesitan infraestructura, acuerdos de capacidad/recuperación o proveedores.
El catálogo compartido contiene los 13 pendientes, responsables y evidencia requerida.

## Ejecutar una ronda

1. Actualiza a la revisión que probarás. En el checkout correspondiente ejecuta
   `git rev-parse HEAD` y conserva el SHA completo; comprueba que corresponde a la
   versión arrancada. El campo de revisión es una declaración manual: el centro
   no autentica el binario que estás ejecutando.
2. Entra como Gerente o Superadmin y abre **Aceptación local** en el menú, ruta
   `/manager/admin/acceptance`. Indica revisión, dispositivo/sistema y navegador/versión.
3. Inicia la ronda. Su contexto queda bloqueado para no atribuir resultados viejos
   a otra versión o equipo. Prueba los cinco casos de cada sección siguiendo la
   acción y el resultado esperado. Usa cuentas de prueba autorizadas y perfiles
   separados para cada rol; las acciones de negocio se ejecutan en sus pantallas,
   nunca al seleccionar un resultado en el centro.
4. Marca conforme, falló o bloqueado según lo observado. Un fallo/bloqueo necesita
   observación breve. No incluyas contraseñas, tokens, OTP, datos de clientes,
   cuentas bancarias ni secretos. Conserva por separado la evidencia saneada.
5. Descarga el JSON, incluso si la ronda está incompleta. Comprueba el archivo
   descargado antes de cerrar la pestaña o sesión. El borrador es temporal y no se
   almacena en el servidor, localStorage o IndexedDB. Cambiar cuenta, rol o
   credenciales retira la ronda. Otra ronda requiere confirmación de retirada.

## Revisar el informe sin aprobarlo automáticamente

Desde el repositorio que contiene el catálogo de esta entrega:

```bash
python scripts/local_acceptance.py /ruta/privada/informe.json \
  --expected-revision SHA_COMPLETO_DE_LA_VERSION_PROBADA \
  --output-dir /ruta/privada/revision-nueva
```

La revisión esperada debe obtenerse independientemente del informe. El directorio
padre debe existir; el de salida debe ser nuevo. Se crean `review.json` y
`review.md` con permisos privados. No se sobrescriben informes anteriores.
La herramienta exige los 15 identificadores, estados, observaciones obligatorias,
fechas UTC y metadatos acotados; rechaza duplicados JSON, archivos excesivos,
campos ajenos, resultados contradictorios y una revisión diferente. Solo verifica
estructura y coherencia: no autentica al autor, al dispositivo ni al binario.
No interpreta texto del informe como instrucciones ni ejecuta acciones de negocio.

El JSON declara siempre `evidence_kind: operator_declaration`,
`acceptance_verified: false` y `changes_readiness: false`. `ready_for_review`
indica únicamente que los 15 resultados se declararon conformes. No es firma,
aprobación administrativa, prueba de un pago ni autorización de producción.
Los ensayos automáticos del CI se identifican como laboratorio y no sustituyen
una ronda humana, aunque todas las comprobaciones automáticas pasen.

## Cerrar criterios con los responsables

| Criterio | Responsable | Revisión necesaria |
| --- | --- | --- |
| Operación | Responsable operativo | Cinco recorridos completos, efectos coherentes, incidencias resueltas y aceptación de la revisión probada |
| Frontend | Usuario y responsable funcional | Cinco recorridos en los dispositivos/navegadores habituales; capturas saneadas y usabilidad aprobada |
| Finanzas | Responsable administrativo | Cinco recorridos, separación de responsables, importes exactos y conciliación de casos/CSV |

La aceptación se registra después de contrastar informe, versión, evidencia y
responsable; no se cierra por pulsar una casilla. Si cada uno de esos tres criterios
se acepta realmente, el avance sería **25/35 (71%)**. Es una proyección condicionada,
no el avance actual. Cada criterio aporta aproximadamente 2,86 puntos porcentuales.

La línea base y los pendientes están en
`frontend/src/data/production-acceptance.json`. La interfaz y la herramienta usan
ese mismo catálogo. Si cambia su significado o sus casos, se debe versionar el
catálogo y revisar la compatibilidad antes de aceptar informes anteriores.
Los informes son privados y deben guardarse fuera de Git y de artefactos públicos.
También se ignoran los nombres de descarga `delivery360-aceptacion-*.json` y la
carpeta local `.delivery360-acceptance/` para reducir inclusiones accidentales.
Renombrar un archivo fuera de esas reglas no lo protege: consérvalo en una ruta privada.

## Retomar una ronda guardada (213)

Con la misma cuenta y rol, introduce de nuevo la revisión, dispositivo y navegador
originales. Selecciona «Informe de aceptación a revisar». El archivo se lee
localmente, con máximo de 64 KiB y cinco segundos; revisa el resumen del modal y
pulsa «Retomar ronda revisada». Cancelar conserva el formulario sin aplicar datos.
El inicio, resultados y notas originales se mantienen. Conserva el archivo fuente
y descarga una copia nueva al terminar. Para otra revisión, equipo o navegador,
inicia otra ronda: no retitules pruebas anteriores. El borrador continúa siendo
temporal y se retira al cambiar la sesión. El archivo no acredita autenticidad
ni aceptación, aunque su estructura sea válida.

## Revisar varios informes y dispositivos (214)

```bash
python scripts/acceptance_matrix.py /ruta/privada/gerente.json /ruta/privada/admin.json \
  --expected-revision SHA_COMPLETO_DE_LA_VERSION_PROBADA \
  --output-dir /ruta/privada/matriz-nueva
```

Admite de 1 a 20 informes y exige una revisión común obtenida independientemente.
Los índices de origen siguen el orden de los argumentos. No incluyas dos
exportaciones de la misma ronda original: escoge explícitamente la instantánea
que corresponda revisar, conservando las otras fuera de la matriz. Una ronda
retomada mantiene el mismo inicio e identidad y no se cuenta como otra prueba.

`matrix.json` conserva procedencia declarada, estados por caso y criterio; omite
las observaciones privadas. `matrix.md` destaca fallos, bloqueos, cobertura
parcial y contradicciones. Un conforme de otro informe no tapa una incidencia.
Varias rondas de la misma cuenta no equivalen a varias personas. Los archivos y
el directorio de salida solicitan permisos privados y deben ser nuevos.

La matriz no autentica cuentas ni equipos, no aprueba criterios y mantiene
22/35 (63%). Los responsables deben contrastarla con originales, evidencia y
versión probada. En la pantalla, «Fallos y bloqueos» y «Sin ejecutar» solo
filtran la vista: la descarga conserva los quince casos y sus notas.
