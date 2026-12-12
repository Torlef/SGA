# Mocks XLSX para pruebas manuales

Fixtures para probar la importación académica y la planilla de docentes del
SGA. Los archivos se generan con `generar_mocks.py`; no se versionan binarios.

## Requisitos

- Ejecutar con el Python del entorno virtual del SGA.
- `openpyxl` ya está en `requirements.txt`.

## Generación

Desde `sistema_aulico/`:

```powershell
.\venv\Scripts\python.exe tests\fixtures\xlsx\generar_mocks.py --validar
```

Los archivos se crean en:

```text
tests/fixtures/xlsx/generated/
```

Esa carpeta está ignorada por Git. Para incluir el archivo de 11 MB que prueba
el límite de subida:

```powershell
.\venv\Scripts\python.exe tests\fixtures\xlsx\generar_mocks.py --incluir-pesado
```

## Datos base

Los mocks usan datos ficticios y autocontenidos:

```text
Docentes:   Ana Pérez (1001), Bruno Gómez (1002), Carla Díaz (1003),
            Diego Ruiz (1004), Elena Ruiz (1005), Fabián Soto (1006)
Carrera:    INGENIERÍA EN COMPUTACIÓN
Período:    1er CUATRIMESTRE 2026
Locaciones: Anasagasti, Tacuarí, Escuelas, San Martin
Aulas:      B103, B202-A, B202-B, Aula 1, Aula 2, 7
```

Algunos de esos datos no existen en una base nueva. La importación puede
crearlos o pedir confirmación.

## Orden recomendado

1. Crear un respaldo de la base.
2. Subir `mock_docentes_2026.xlsx` en `/docentes/planilla`.
3. Subir los mocks académicos en `/importar`.
4. Revisar siempre el preview antes de confirmar.
5. Restaurar el respaldo al terminar.

Cada mock supone una base limpia o un punto de partida controlado. Si se
importan varios mocks sobre la misma base sin restaurar el respaldo, aparecen
conflictos con las asignaciones ya importadas. Eso es esperado y no significa
que el mock esté roto.

## Archivos válidos

| Archivo | Materias | Comisiones | Qué prueba |
|---|---:|---:|---|
| `mock_docentes_2026.xlsx` | — | — | Altas, actualización por legajo, inactivos, duplicados y carreras/materias inexistentes |
| `mock_computacion_legajos_2026.xlsx` | 5 | 6 | Legajo con nombre distinto, fallback por nombre, docente nuevo, virtual, híbrida, sin cupo y sesiones múltiples |
| `mock_electronica_conflictos_2026.xlsx` | 5 | 6 | Conflicto de aula, conflicto de docente, régimen anual, aula combinada y virtual |
| `mock_itel_virtual_hibrida_2026.xlsx` | 5 | 7 | Presencial, virtual, híbrida, aula cargada en virtual, locación nueva y sin cupo |
| `mock_formato_alternativo_2026.xlsx` | 6 | 6 | Columnas en otro orden, `ASIGNATURA`, `PROFESOR`, `HORA`, aula/cupo numéricos y código combinado |
| `mock_errores_2026.xlsx` | 7 | 8 | Cupo 250/0, sin aula, locación fantasma, duplicado, día/hora inválidos y docente desconocido |
| `mock_sin_carrera_2026.xlsx` | 1 | 1 | Metadata sin carrera para elegir “Sin carrera” |
| `mock_sin_periodo_2026.xlsx` | 1 | 1 | Metadata sin período para probar el error o la creación |
| `mock_codigos_duplicados_2026.xlsx` | 1 | 2 | Mismo código con dos nombres distintos |
| `mock_grande_2026.xlsx` | 12 | 96 | Performance de preview, confirmación, listado, calendario y reportes |

## Resultados esperados

### `mock_docentes_2026.xlsx`

- Se importa desde `/docentes/planilla`, no desde `/importar`. Si se sube a
  `/importar`, el sistema ahora avisa que es una planilla de docentes.

- Ana Pérez, Bruno Gómez, Carla Díaz, Diego Ruiz, Elena Ruiz y Fabián Soto se
  crean o actualizan por legajo.
- `Docente Sin Legajo` se crea sin legajo.
- `Docente Inactivo` queda inactivo.
- `Bruno Gómez` con legajo `1001` choca con Ana Pérez: debe avisar y no
  modificar a ninguno de los dos.
- `Docente Carrera Inexistente` debe advertir por carrera y materia no
  encontradas.

### `mock_computacion_legajos_2026.xlsx`

- La primera fila tiene nombre distinto pero legajo `1001`: debe vincular a Ana
  Pérez por legajo.
- La segunda fila tiene legajo `NO-EXISTE` pero nombre `Bruno Gómez`: debe
  vincular por nombre.
- `Docente Nuevo` / `9001` debe quedar como no registrado.
- La fila virtual debe quedar sin aula y avisar que falta el link.
- La fila híbrida debe conservar el aula de referencia.
- La fila sin cupo debe usar el valor predeterminado o advertir.
- `B7001` debe tener dos comisiones.

### `mock_electronica_conflictos_2026.xlsx`

- `E1001` y `E1002`: mismo día, aula y horario → conflicto de aula.
- `E1001` y `E1003`: mismo docente en horarios superpuestos → conflicto de
  docente.
- `E1003`: régimen anual.
- `E1004`: aula combinada `B202-A-B`.
- `E1005`: virtual y una segunda sesión presencial.

### `mock_itel_virtual_hibrida_2026.xlsx`

- `EL553` tiene comisión presencial, virtual y virtual con aula cargada; la
  virtual no debe ocupar aula.
- `EL409`: híbrida con aula de referencia.
- `EL410`: locación nueva `San Martin` y aula `7`.
- `EL411`: sin cupo.

### `mock_formato_alternativo_2026.xlsx`

- Reconoce `ASIGNATURA`, `PROFESOR` y `HORA` aunque estén en otro orden.
- `B5627 / B0047` se toma como un código combinado.
- `7.0` se normaliza a `7`.
- `40.0` se normaliza a `40`.
- `MIÉRCOLES` y `9 a 13` se interpretan correctamente.

### `mock_errores_2026.xlsx`

- Las filas con día u hora inválidos se omiten.
- `B9002` y `B9003` deben avisar por cupo fuera de rango.
- `B9004` debe avisar por presencial sin aula.
- `B9005` debe avisar por locación inexistente.
- `B9008` y `B9009` deben avisar por docente o legajo desconocido.
- El duplicado de `B9001` no debe crear dos asignaciones iguales.

### `mock_sin_carrera_2026.xlsx`

- El preview muestra una advertencia de carrera no detectada.
- Se puede elegir una carrera existente o confirmar como "Sin carrera / Sin
  asignar".

### `mock_sin_periodo_2026.xlsx`

- El preview muestra el error de período faltante y deshabilita la confirmación.
- La importación no crea un período genérico ni confirma hasta corregir la
  planilla o crear el período.

### `mock_codigos_duplicados_2026.xlsx`

- El preview muestra una advertencia de código repetido con nombres distintos.
- Debe quedar una sola materia `DUP101` con dos comisiones.
- El nombre de la primera aparición se conserva.

### `mock_grande_2026.xlsx`

- Sirve para medir tiempos de preview, confirmación, listado, calendario y
  reportes.
- Revisar paginación, filtros y respuesta general.

## Archivos inválidos

| Archivo | Resultado esperado |
|---|---|
| `mock_sin_headers.xlsx` | “No se pudo encontrar la fila de headers” |
| `mock_vacio.xlsx` | Mismo error de headers |
| `mock_corrupto.xlsx` | “El archivo no es un Excel .xlsx válido” |
| `mock_invalido.txt` | Error de formato |
| `mock_invalido.xls` | Error de formato |
| `mock_pesado_11mb.xlsx` | Error por límite de subida de 10 MB |

`mock_pesado_11mb.xlsx` solo se genera con `--incluir-pesado` y no es un Excel
válido: se usa únicamente para probar el límite de tamaño.

## Notas

- Todos los datos son ficticios.
- Varios mocks crean materias, asignaciones, docentes, locaciones y aulas.
- Usar un respaldo antes de probar y restaurarlo al terminar.
- Los archivos generados no se incluyen en `dist/SGA`.
- El script es la fuente de verdad: si cambia el parser, actualizar el script.
