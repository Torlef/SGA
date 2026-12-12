"""Generador de mocks XLSX para pruebas manuales del SGA."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

ROJO = "8B1A1A"
SALIDA_POR_DEFECTO = Path(__file__).resolve().parent / "generated"
RAIZ_APP = Path(__file__).resolve().parents[3]

CARRERA = "INGENIERÍA EN COMPUTACIÓN"
PERIODO = "1er CUATRIMESTRE 2026"
ANIO = "1° AÑO"

DOCENTES = [
    ("Ana Pérez", "1001"),
    ("Bruno Gómez", "1002"),
    ("Carla Díaz", "1003"),
    ("Diego Ruiz", "1004"),
    ("Elena Ruiz", "1005"),
    ("Fabián Soto", "1006"),
]


def _estilizar(hoja, fila_header: int, columnas: int, filas: int) -> None:
    """Aplica encabezado, anchos, filtro y panel congelado."""
    for celda in hoja[fila_header]:
        celda.font = Font(bold=True, color="FFFFFF")
        celda.fill = PatternFill("solid", fgColor=ROJO)
        celda.alignment = Alignment(
            horizontal="center", vertical="center", wrap_text=True
        )
    hoja.row_dimensions[fila_header].height = 32
    for columna in range(1, columnas + 1):
        letra = get_column_letter(columna)
        hoja.column_dimensions[letra].width = 18
    hoja.freeze_panes = f"A{fila_header + 1}"
    hoja.auto_filter.ref = (
        f"A{fila_header}:{get_column_letter(columnas)}" f"{fila_header + filas}"
    )


def _programacion(
    salida: Path,
    nombre: str,
    carrera: str | None,
    periodo: str | None,
    anio: str,
    headers: list[str],
    filas: list[list[object]],
    fila_header: int = 7,
) -> None:
    """Genera un Excel de programación académica."""
    libro = Workbook()
    hoja = libro.active
    hoja.title = "Hoja1"
    hoja["A1"] = "PROGRAMACIÓN ACADÉMICA"
    hoja["A1"].font = Font(bold=True, size=14, color=ROJO)
    if carrera:
        hoja["A2"] = carrera
        hoja["A2"].font = Font(bold=True, size=12)
    hoja["A3"] = "Sede Andina - San Carlos de Bariloche"
    if periodo:
        hoja["A4"] = periodo
        hoja["A4"].font = Font(bold=True, size=11)
    hoja["A6"] = anio
    hoja["A6"].font = Font(bold=True)
    for columna, header in enumerate(headers, 1):
        hoja.cell(row=fila_header, column=columna, value=header)
    for numero_fila, fila in enumerate(filas, fila_header + 1):
        for columna, valor in enumerate(fila, 1):
            hoja.cell(row=numero_fila, column=columna, value=valor)
    _estilizar(hoja, fila_header, len(headers), len(filas))
    libro.save(salida / nombre)


def _docentes(salida: Path) -> None:
    """Genera la planilla de docentes."""
    libro = Workbook()
    hoja = libro.active
    hoja.title = "Docentes"
    headers = [
        "Nombre",
        "Legajo",
        "Email",
        "Telefono",
        "Activo",
        "Observaciones",
        "Carreras",
        "Materias",
    ]
    for columna, header in enumerate(headers, 1):
        hoja.cell(row=1, column=columna, value=header)
    filas = [
        [
            "Ana Pérez",
            "1001",
            "ana@example.com",
            "+54 9 294 411-1001",
            "SI",
            "Docente base",
            None,
            None,
        ],
        [
            "Bruno Gómez",
            "1002",
            "bruno@example.com",
            "+54 9 294 411-1002",
            "SI",
            "Docente base",
            None,
            None,
        ],
        [
            "Carla Díaz",
            "1003",
            "carla@example.com",
            "+54 9 294 411-1003",
            "SI",
            "Docente base",
            None,
            None,
        ],
        [
            "Diego Ruiz",
            "1004",
            "diego@example.com",
            "+54 9 294 411-1004",
            "SI",
            "Docente base",
            None,
            None,
        ],
        [
            "Elena Ruiz",
            "1005",
            "elena@example.com",
            "+54 9 294 411-1005",
            "SI",
            "Docente base",
            None,
            None,
        ],
        [
            "Fabián Soto",
            "1006",
            "fabian@example.com",
            "+54 9 294 411-1006",
            "SI",
            "Docente base",
            None,
            None,
        ],
        [
            "Docente Sin Legajo",
            None,
            "sinlegajo@example.com",
            None,
            "SI",
            "Sin legajo",
            None,
            None,
        ],
        [
            "Docente Inactivo",
            "1007",
            "inactivo@example.com",
            None,
            "NO",
            "Inactivo",
            None,
            None,
        ],
        [
            "Bruno Gómez",
            "1001",
            "duplicado@example.com",
            None,
            "SI",
            "Legajo duplicado de Ana Pérez",
            None,
            None,
        ],
        [
            "Docente Carrera Inexistente",
            "1008",
            None,
            None,
            "SI",
            "Carrera y materia inexistentes",
            "Carrera Inexistente",
            "Materia Inexistente",
        ],
    ]
    for numero_fila, fila in enumerate(filas, 2):
        for columna, valor in enumerate(fila, 1):
            hoja.cell(row=numero_fila, column=columna, value=valor)
    _estilizar(hoja, 1, len(headers), len(filas))
    libro.save(salida / "mock_docentes_2026.xlsx")


def _headers_computacion() -> list[str]:
    """Headers del formato Computación."""
    return [
        "Codigo SIU",
        "MATERIA",
        "TEOR/PRACT - COMISION",
        "DÍA",
        "LUGAR",
        "AULA",
        "HORA",
        "CUPO",
        "DOCENTE",
        "AUXILIAR",
        "LEGAJO",
        "Promociona si/no - con cuanto",
        "Observaciones",
    ]


def _headers_electronica() -> list[str]:
    """Headers del formato Electrónica."""
    return [
        "Codigo SIU",
        "MATERIA",
        "Cuatrimestral / anual",
        "teor / pract - comision",
        "DIA",
        "LUGAR",
        "AULA",
        "HORARIO",
        "CUPO",
        "DOCENTE",
        "AUXILIAR",
        "LEGAJO",
        "PROMOCIONA (NOTA)/NO",
    ]


def _headers_itel() -> list[str]:
    """Headers del formato ITEL."""
    return [
        "ASIGNATURA",
        "CÓDIGO",
        "RÉGIMEN",
        "TEOR/PRAC COMISIÓN",
        "DÍA",
        "LUGAR/MODALIDAD",
        "AULA",
        "HORARIO",
        "PROFESOR",
        "AUXILIAR",
        "LEGAJO",
        "Promoc SI(nota)/NO",
        "CUPO",
    ]


def _generar_validos(salida: Path) -> None:
    """Genera todos los mocks válidos."""
    _programacion(
        salida,
        "mock_computacion_legajos_2026.xlsx",
        CARRERA,
        PERIODO,
        ANIO,
        _headers_computacion(),
        [
            [
                "B7001",
                "Programación I",
                "T-P",
                "Lunes",
                "Anasagasti",
                "B103",
                "15:00 a 19:00",
                40,
                "Nombre Distinto",
                "Auxiliar Ejemplo",
                "1001",
                "NO",
                "Legajo de Ana Pérez con nombre distinto",
            ],
            [
                None,
                None,
                "Prac",
                "Miércoles",
                "Anasagasti",
                "B103",
                "15:00 a 17:00",
                40,
                "Bruno Gómez",
                None,
                "NO-EXISTE",
                "NO",
                "Fallback por nombre",
            ],
            [
                "B7002",
                "Bases de Datos",
                "Teo",
                "Martes",
                "Tacuarí",
                "B202-A",
                "09:00 a 13:00",
                35,
                "Docente Nuevo",
                None,
                "9001",
                "NO",
                "Docente no registrado",
            ],
            [
                "B7003",
                "Ingeniería de Software - Virtual",
                "T-P",
                "Jueves",
                "Virtual",
                "Virtual",
                "18:00 a 21:00",
                45,
                "Ana Pérez",
                None,
                None,
                "NO",
                "Virtual sin link",
            ],
            [
                "B7004",
                "Redes - Híbrida",
                "T-P",
                "Viernes",
                "Anasagasti",
                "B202-B",
                "14:00 a 18:00",
                30,
                "Bruno Gómez",
                None,
                "1002",
                "SI (7)",
                "Híbrida con aula de referencia",
            ],
            [
                "B7005",
                "Base de Datos II",
                "Teo",
                "Sábado",
                "Escuelas",
                "Aula 1",
                "08:00 a 12:00",
                None,
                "Ana Pérez",
                None,
                "1001",
                "NO",
                "Sin cupo",
            ],
        ],
    )
    _programacion(
        salida,
        "mock_electronica_conflictos_2026.xlsx",
        "INGENIERÍA ELECTRÓNICA",
        PERIODO,
        ANIO,
        _headers_electronica(),
        [
            [
                "E1001",
                "Análisis de Circuitos",
                "Cuatrimestral",
                "T-P",
                "Martes",
                "Anasagasti",
                "B103",
                "09:00 a 13:00",
                40,
                "Ana Pérez",
                None,
                "1001",
                "SI (7)",
            ],
            [
                "E1002",
                "Electrónica Digital",
                "Cuatrimestral",
                "Teo",
                "Martes",
                "Anasagasti",
                "B103",
                "09:00 a 13:00",
                35,
                "Bruno Gómez",
                None,
                "1002",
                "NO",
            ],
            [
                "E1003",
                "Física Electrónica",
                "Anual",
                "T-P",
                "Martes",
                "Tacuarí",
                "B202-A",
                "09:00 a 12:00",
                30,
                "Ana Pérez",
                None,
                "1001",
                "NO",
            ],
            [
                "E1004",
                "Taller de Medición",
                "Cuatrimestral",
                "Prac",
                "Jueves",
                "Anasagasti",
                "B202-A-B",
                "14:00 a 18:00",
                25,
                "Docente Nuevo",
                None,
                "9002",
                "NO",
            ],
            [
                "E1005",
                "Comunicaciones",
                "Cuatrimestral",
                "Teo",
                "Viernes",
                "Virtual",
                "Virtual",
                "18:00 a 21:00",
                50,
                "Bruno Gómez",
                None,
                None,
                "NO",
            ],
            [
                None,
                None,
                "Cuatrimestral",
                "Prac",
                "Lunes",
                "Tacuarí",
                "B202-A",
                "10:00 a 12:00",
                40,
                "Ana Pérez",
                None,
                "1001",
                "NO",
            ],
        ],
    )
    _programacion(
        salida,
        "mock_itel_virtual_hibrida_2026.xlsx",
        "LICENCIATURA EN DISEÑO ARTÍSTICO AUDIOVISUAL",
        PERIODO,
        ANIO,
        _headers_itel(),
        [
            [
                "Comunicación y Semiótica PRESENCIAL",
                "EL553",
                "C",
                "1",
                "Viernes",
                "Anasagasti",
                "B103",
                "14:00 a 18:00",
                "Ana Pérez",
                None,
                "1001",
                "SI (7)",
                30,
            ],
            [
                "Comunicación y Semiótica VIRTUAL",
                "EL553",
                "C",
                "2",
                "Jueves",
                "Virtual",
                "Virtual",
                "14:00 a 18:00",
                "Bruno Gómez",
                None,
                "1002",
                "SI (7)",
                30,
            ],
            [
                "Fotografía y Cámara I",
                "EL408",
                "C",
                "1",
                "Miércoles",
                "Anasagasti",
                "B202-A",
                "18:00 a 22:00",
                "Docente Nuevo",
                "Angel Arozamena",
                "9003",
                "SI (7)",
                25,
            ],
            [
                "Taller de Edición - Híbrida",
                "EL409",
                "C",
                "1",
                "Martes",
                "Tacuarí",
                "B202-A",
                "09:00 a 13:00",
                "Ana Pérez",
                None,
                "1001",
                "NO",
                20,
            ],
            [
                "Producción Audiovisual",
                "EL410",
                "C",
                "1",
                "Lunes",
                "San Martin",
                "7",
                "14:00 a 18:00",
                "Bruno Gómez",
                None,
                None,
                "NO",
                35,
            ],
            [
                "Sonido y Registro",
                "EL411",
                "C",
                "1",
                "Sábado",
                "Escuelas",
                "Aula 1",
                "08:00 a 12:00",
                "Ana Pérez",
                None,
                None,
                "NO",
                None,
            ],
            [
                "Comunicación y Semiótica VIRTUAL",
                "EL553",
                "C",
                "3",
                "Lunes",
                "Virtual",
                "B103",
                "14:00 a 18:00",
                "Bruno Gómez",
                None,
                "1002",
                "SI (7)",
                30,
            ],
        ],
    )
    _programacion(
        salida,
        "mock_formato_alternativo_2026.xlsx",
        CARRERA,
        PERIODO,
        ANIO,
        [
            "DÍA",
            "LUGAR",
            "AULA",
            "HORA",
            "CÓDIGO SIU",
            "ASIGNATURA",
            "RÉGIMEN",
            "TEOR/PRAC - COMISIÓN",
            "CUPO",
            "PROFESOR",
            "AUXILIAR",
            "LEGAJO",
            "OBSERVACIONES",
        ],
        [
            [
                "MIÉRCOLES",
                "Anasagasti",
                "B103",
                "9 a 13",
                "B8001",
                "Álgebra y Geometría",
                "Cuatrimestral",
                "T-P",
                40.0,
                "Ana Pérez",
                None,
                "1001",
                "Fila válida",
            ],
            [
                "Jueves",
                "Tacuarí",
                "B202-A",
                "14:00 a 18:00",
                "B8002",
                "Física I",
                "Cuatrimestral",
                "Teo",
                35,
                "Bruno Gómez",
                None,
                "NO-EXISTE",
                "Fallback por nombre",
            ],
            [
                "Viernes",
                "Virtual",
                "Virtual",
                "18:00 a 21:00",
                "B8003",
                "Programación Web - Virtual",
                "Cuatrimestral",
                "T-P",
                45,
                "Docente Nuevo",
                None,
                "9004",
                "Virtual",
            ],
            [
                "Martes",
                "Anasagasti",
                "7.0",
                "10:00 a 12:00",
                "B8004",
                "Química General",
                "Anual",
                "Prac",
                30,
                "Ana Pérez",
                None,
                "1001",
                "Aula numérica",
            ],
            [
                "Lunes",
                "Escuelas",
                "Aula 1",
                "08:00 a 10:00",
                "B5627 / B0047",
                "Sistemas de Representación",
                "Cuatrimestral",
                "T-P",
                40,
                "Bruno Gómez",
                None,
                "1002",
                "Código combinado",
            ],
            [
                "Sábado",
                "San Martin",
                "7",
                "10:00 a 13:00",
                "B8005",
                "Electrónica Básica",
                "Cuatrimestral",
                "Teo",
                None,
                "Ana Pérez",
                None,
                None,
                "Sin cupo y locación nueva",
            ],
        ],
    )
    _programacion(
        salida,
        "mock_errores_2026.xlsx",
        CARRERA,
        PERIODO,
        ANIO,
        _headers_computacion(),
        [
            [
                "B9001",
                "Materia Válida",
                "T-P",
                "Lunes",
                "Anasagasti",
                "B103",
                "08:00 a 10:00",
                30,
                "Ana Pérez",
                None,
                "1001",
                "NO",
                "Control válido",
            ],
            [
                "B9002",
                "Cupo Excesivo",
                "T-P",
                "Martes",
                "Anasagasti",
                "B202-A",
                "10:00 a 12:00",
                250,
                "Bruno Gómez",
                None,
                "1002",
                "NO",
                "Cupo mayor a 200",
            ],
            [
                "B9003",
                "Cupo Cero",
                "T-P",
                "Miércoles",
                "Tacuarí",
                "B202-A",
                "12:00 a 14:00",
                0,
                "Ana Pérez",
                None,
                "1001",
                "NO",
                "Cupo cero",
            ],
            [
                "B9004",
                "Presencial Sin Aula",
                "Teo",
                "Jueves",
                "Anasagasti",
                None,
                "14:00 a 16:00",
                30,
                "Bruno Gómez",
                None,
                "1002",
                "NO",
                "Sin aula",
            ],
            [
                "B9005",
                "Locación Fantasma",
                "T-P",
                "Viernes",
                "Locación Fantasma",
                "999",
                "16:00 a 18:00",
                30,
                "Ana Pérez",
                None,
                "1001",
                "NO",
                "Locación nueva/inexistente",
            ],
            [
                "B9001",
                "Materia Válida",
                "T-P",
                "Lunes",
                "Anasagasti",
                "B103",
                "08:00 a 10:00",
                30,
                "Ana Pérez",
                None,
                "1001",
                "NO",
                "Duplicado exacto",
            ],
            [
                "B9006",
                "Día Inválido",
                "T-P",
                "FERIADO",
                "Anasagasti",
                "B103",
                "08:00 a 10:00",
                30,
                "Bruno Gómez",
                None,
                "1002",
                "NO",
                "Día inválido",
            ],
            [
                "B9007",
                "Hora Inválida",
                "T-P",
                "Lunes",
                "Anasagasti",
                "B103",
                "TARDE",
                30,
                "Ana Pérez",
                None,
                "1001",
                "NO",
                "Hora inválida",
            ],
            [
                "B9008",
                "Sin Docente",
                "T-P",
                "Martes",
                "Tacuarí",
                "B202-A",
                "08:00 a 10:00",
                30,
                None,
                None,
                None,
                "NO",
                "Sin docente",
            ],
            [
                "B9009",
                "Legajo Desconocido",
                "T-P",
                "Miércoles",
                "Anasagasti",
                "B202-A",
                "10:00 a 12:00",
                30,
                "Docente Desconocido",
                None,
                "9999",
                "NO",
                "Docente/legajo desconocido",
            ],
        ],
    )
    _programacion(
        salida,
        "mock_sin_carrera_2026.xlsx",
        None,
        PERIODO,
        ANIO,
        _headers_computacion(),
        [
            [
                "SC001",
                "Materia Sin Carrera",
                "T-P",
                "Lunes",
                "Anasagasti",
                "B103",
                "08:00 a 10:00",
                30,
                "Ana Pérez",
                None,
                "1001",
                "NO",
                "Sin carrera detectada",
            ],
        ],
    )
    _programacion(
        salida,
        "mock_sin_periodo_2026.xlsx",
        CARRERA,
        None,
        ANIO,
        _headers_computacion(),
        [
            [
                "SP001",
                "Materia Sin Período",
                "T-P",
                "Martes",
                "Anasagasti",
                "B103",
                "10:00 a 12:00",
                30,
                "Ana Pérez",
                None,
                "1001",
                "NO",
                "Sin período",
            ],
        ],
    )
    _programacion(
        salida,
        "mock_codigos_duplicados_2026.xlsx",
        CARRERA,
        PERIODO,
        ANIO,
        _headers_computacion(),
        [
            [
                "DUP101",
                "Materia Original",
                "T-P",
                "Lunes",
                "Anasagasti",
                "B103",
                "08:00 a 10:00",
                30,
                "Ana Pérez",
                None,
                "1001",
                "NO",
                "Primera aparición",
            ],
            [
                "DUP101",
                "Materia Duplicada",
                "Teo",
                "Miércoles",
                "Tacuarí",
                "B202-A",
                "10:00 a 12:00",
                30,
                "Bruno Gómez",
                None,
                "1002",
                "NO",
                "Mismo código, otro nombre",
            ],
        ],
    )
    _generar_grande(salida)


def _generar_grande(salida: Path) -> None:
    """Genera el mock de performance con 12 materias y 96 comisiones."""
    dias = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado"]
    franjas = [
        ("08:00", "10:00"),
        ("10:00", "12:00"),
        ("14:00", "16:00"),
        ("16:00", "18:00"),
    ]
    ubicaciones = [
        ("Anasagasti", "B103"),
        ("Anasagasti", "B202-A"),
        ("Tacuarí", "B103"),
        ("Tacuarí", "B202-A"),
        ("Escuelas", "Aula 1"),
        ("Escuelas", "Aula 2"),
    ]
    combinaciones = [
        (dia, franja, locacion, aula)
        for dia in dias
        for franja in franjas
        for locacion, aula in ubicaciones
    ]
    filas: list[list[object]] = []
    indice = 0
    for materia in range(1, 13):
        codigo = f"G{materia:04d}"
        nombre = f"Materia G{materia:02d}"
        for comision in ("Teo", "Prac"):
            for sesion in range(4):
                dia, (inicio, fin), locacion, aula = combinaciones[indice]
                docente, legajo = DOCENTES[indice % len(DOCENTES)]
                filas.append(
                    [
                        codigo if sesion == 0 else None,
                        nombre if sesion == 0 else None,
                        comision,
                        dia,
                        locacion,
                        aula,
                        f"{inicio} a {fin}",
                        30 + materia,
                        docente,
                        None,
                        legajo,
                        "NO",
                        f"Sesión {sesion + 1}",
                    ]
                )
                indice += 1
    _programacion(
        salida,
        "mock_grande_2026.xlsx",
        CARRERA,
        PERIODO,
        ANIO,
        _headers_computacion(),
        filas,
    )


def _generar_invalidos(salida: Path, incluir_pesado: bool) -> None:
    """Genera archivos inválidos y el archivo de límite de subida."""
    (salida / "mock_invalido.txt").write_text(
        "Esto no es un Excel.\n", encoding="utf-8"
    )
    (salida / "mock_invalido.xls").write_text(
        "Esto tampoco es un Excel válido.\n", encoding="utf-8"
    )
    (salida / "mock_corrupto.xlsx").write_bytes(
        b"esto no es un archivo zip de Excel"
    )

    libro_sin_headers = Workbook()
    hoja_sin_headers = libro_sin_headers.active
    hoja_sin_headers["A1"] = "PROGRAMACIÓN ACADÉMICA"
    hoja_sin_headers["A2"] = CARRERA
    hoja_sin_headers["A4"] = PERIODO
    libro_sin_headers.save(salida / "mock_sin_headers.xlsx")

    libro_vacio = Workbook()
    libro_vacio.active.title = "Hoja1"
    libro_vacio.save(salida / "mock_vacio.xlsx")

    if incluir_pesado:
        (salida / "mock_pesado_11mb.xlsx").write_bytes(
            b"0" * (11 * 1024 * 1024)
        )


def _validar_docentes(salida: Path) -> None:
    """Valida nombres, legajos, correos y telefonos de la planilla."""
    from modulos.academico.validaciones import (
        error_email,
        error_legajo,
        error_nombre_docente,
        error_telefono,
    )

    libro = load_workbook(salida / "mock_docentes_2026.xlsx", data_only=True)
    hoja = libro.active
    filas = list(hoja.iter_rows(values_only=True))
    errores = []
    for numero, fila in enumerate(filas[1:], 2):
        nombre, legajo, email, telefono = fila[:4]
        validaciones = (
            ("nombre", error_nombre_docente(nombre)),
            ("legajo", error_legajo(legajo)),
            ("email", error_email(email)),
            ("telefono", error_telefono(telefono)),
        )
        for campo, error in validaciones:
            if error:
                errores.append(f"Fila {numero}, {campo}: {error}")
    libro.close()
    if errores:
        raise SystemExit("\n".join(errores))
    print("Validación de docentes: OK")


def _validar(salida: Path) -> None:
    """Valida los mocks válidos con el parser real."""
    sys.path.insert(0, str(RAIZ_APP))
    from modulos.programacion.parser_excel import parsear_excel

    esperados = {
        "mock_computacion_legajos_2026.xlsx": (5, 6),
        "mock_electronica_conflictos_2026.xlsx": (5, 6),
        "mock_itel_virtual_hibrida_2026.xlsx": (5, 7),
        "mock_formato_alternativo_2026.xlsx": (6, 6),
        "mock_errores_2026.xlsx": (7, 8),
        "mock_sin_carrera_2026.xlsx": (1, 1),
        "mock_sin_periodo_2026.xlsx": (1, 1),
        "mock_codigos_duplicados_2026.xlsx": (1, 2),
        "mock_grande_2026.xlsx": (12, 96),
    }
    errores = []
    for nombre, (materias_esperadas, comisiones_esperadas) in esperados.items():
        datos = parsear_excel(salida / nombre)
        materias = datos.get("materias", [])
        comisiones = sum(
            len(materia.get("comisiones", [])) for materia in materias
        )
        if (len(materias), comisiones) != (
            materias_esperadas,
            comisiones_esperadas,
        ):
            errores.append(
                f"{nombre}: esperado "
                f"{materias_esperadas}/{comisiones_esperadas}, "
                f"obtenido {len(materias)}/{comisiones}"
            )
    if errores:
        raise SystemExit("\n".join(errores))
    print("Validación del parser: OK")
    _validar_docentes(salida)


def main() -> None:
    """Genera los mocks y opcionalmente los valida."""
    parser = argparse.ArgumentParser(
        description="Genera mocks XLSX para pruebas manuales del SGA."
    )
    parser.add_argument(
        "--salida",
        type=Path,
        default=SALIDA_POR_DEFECTO,
        help="Carpeta de salida (por defecto: generated/).",
    )
    parser.add_argument(
        "--incluir-pesado",
        action="store_true",
        help="Genera el archivo de 11 MB para probar el límite de subida.",
    )
    parser.add_argument(
        "--validar",
        action="store_true",
        help="Valida los mocks con el parser real.",
    )
    args = parser.parse_args()
    args.salida.mkdir(parents=True, exist_ok=True)
    _docentes(args.salida)
    _generar_validos(args.salida)
    _generar_invalidos(args.salida, args.incluir_pesado)
    print(f"Mocks generados en: {args.salida}")
    if args.validar:
        _validar(args.salida)


if __name__ == "__main__":
    main()
