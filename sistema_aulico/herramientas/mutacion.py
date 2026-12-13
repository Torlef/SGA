"""Mutacion curada sobre reglas y parser de Excel.

Aplica un conjunto acotado de mutantes sobre una copia temporal del
proyecto, corre las pruebas dirigidas y reporta cuantos mutantes mata la
suite. Es el plan B cuando la corrida completa de mutmut no es practicable.

Uso:
    python herramientas/mutacion.py
    python herramientas/mutacion.py --detalle
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PRUEBAS = (
    "tests/test_logica.py",
    "tests/test_parser_excel.py",
    "tests/test_aulas_combinadas.py",
)
IGNORAR = shutil.ignore_patterns(
    "venv",
    "mutants",
    ".git",
    "__pycache__",
    "*.pyc",
    "artifacts",
    "*.log",
    "*.db",
    "*.db-shm",
    "*.db-wal",
    "cobertura*.json",
    "pytest_*.xml",
)
OBJETIVO = 90.0


@dataclass(frozen=True)
class Mutante:
    """Describe un cambio textual controlado sobre un archivo.

    Attributes:
        archivo: Ruta relativa del archivo a mutar.
        original: Texto exacto que se reemplaza.
        reemplazo: Texto nuevo.
        descripcion: Resumen legible del mutante.
    """

    archivo: str
    original: str
    reemplazo: str
    descripcion: str


MUTANTES = (
    Mutante(
        "modulos/programacion/reglas/tiempo.py",
        "return i1 < f2 and i2 < f1",
        "return i1 < f2 or i2 < f1",
        "horarios: and por or",
    ),
    Mutante(
        "modulos/programacion/reglas/tiempo.py",
        "return i1 < f2 and i2 < f1",
        "return i1 <= f2 and i2 < f1",
        "horarios: borde de inicio",
    ),
    Mutante(
        "modulos/programacion/reglas/aulas.py",
        "total = aula.capacidad or 0",
        "total = 0",
        "capacidad: ignora el aula",
    ),
    Mutante(
        "modulos/programacion/reglas/aulas.py",
        "if diferencia < 0:",
        "if diferencia <= 0:",
        "capacidad: borde de exceso",
    ),
    Mutante(
        "modulos/programacion/reglas/aulas.py",
        "if diferencia > capacidad * UMBRAL_AULA_SUBUTILIZADA:",
        "if diferencia < capacidad * UMBRAL_AULA_SUBUTILIZADA:",
        "capacidad: comparacion invertida",
    ),
    Mutante(
        "modulos/programacion/reglas/aulas.py",
        "if iniAsig < iniLoc or finAsig > finLoc:",
        "if iniAsig < iniLoc and finAsig > finLoc:",
        "horario: or por and",
    ),
    Mutante(
        "modulos/programacion/reglas/aulas.py",
        'if tipoUso != "posgrado":',
        'if tipoUso == "posgrado":',
        "posgrado: comparacion invertida",
    ),
    Mutante(
        "modulos/programacion/reglas/aulas.py",
        "ids.add(adyacente)",
        "ids.add(aula.id_aula)",
        "incompatibles: no agrega la adyacente",
    ),
    Mutante(
        "modulos/programacion/reglas/aulas.py",
        "if adyacente:\n                ids.add(adyacente)",
        "if not adyacente:\n                ids.add(adyacente)",
        "incompatibles: invierte el chequeo",
    ),
    Mutante(
        "modulos/programacion/reglas/aulas.py",
        "if adyacente:\n                total += adyacente.capacidad or 0",
        "if not adyacente:\n                total += adyacente.capacidad or 0",
        "capacidad: invierte el chequeo",
    ),
    Mutante(
        "modulos/programacion/reglas/aulas.py",
        "if aula.abrible:\n"
        "                incompatibles[aula.id_aula].add(adyacente)",
        "if not aula.abrible:\n"
        "                incompatibles[aula.id_aula].add(adyacente)",
        "sugerencias: invierte abrible",
    ),
    Mutante(
        "modulos/programacion/reglas/conflictos.py",
        "if not _recurrencias_se_superponen(",
        "if _recurrencias_se_superponen(",
        "conflictos: fechas invertidas",
    ),
    Mutante(
        "modulos/programacion/reglas/conflictos.py",
        "if not horarios_se_superponen(",
        "if horarios_se_superponen(",
        "conflictos: horarios invertidos",
    ),
    Mutante(
        "modulos/programacion/reglas/conflictos.py",
        "asignacion_a.idMateria is not None",
        "asignacion_a.idMateria is None",
        "conflictos: misma clase invertida",
    ),
    Mutante(
        "modulos/programacion/reglas/conflictos.py",
        "return not _es_misma_clase(asignacion_a, asignacion_b)",
        "return _es_misma_clase(asignacion_a, asignacion_b)",
        "conflictos: resultado invertido",
    ),
    Mutante(
        "modulos/programacion/reglas/horarios.py",
        "if franjas:\n        return _en_franjas(inicio, duracion, franjas)",
        "if not franjas:\n        return _en_franjas("
        "inicio, duracion, franjas)",
        "horarios: invierte franjas",
    ),
    Mutante(
        "modulos/programacion/reglas/horarios.py",
        "if not horario:\n        return []",
        "if horario:\n        return []",
        "horarios: invierte apertura",
    ),
    Mutante(
        "modulos/programacion/reglas/validacion.py",
        'if not disponibilidad["ok"]:\n'
        '        errores.append(disponibilidad["mensaje"])\n'
        "    horario = verificar_horario_locacion(",
        'if disponibilidad["ok"]:\n'
        '        errores.append(disponibilidad["mensaje"])\n'
        "    horario = verificar_horario_locacion(",
        "validacion: aula invertida",
    ),
    Mutante(
        "modulos/programacion/reglas/validacion.py",
        'if not horario["ok"]:\n        errores.append(horario["mensaje"])\n'
        "    return errores\n\n\ndef _errores_docente(",
        'if horario["ok"]:\n        errores.append(horario["mensaje"])\n'
        "    return errores\n\n\ndef _errores_docente(",
        "validacion: locacion invertida",
    ),
    Mutante(
        "modulos/programacion/reglas/validacion.py",
        'if capacidad.get("advertencia"):',
        'if not capacidad.get("advertencia"):',
        "validacion: capacidad invertida",
    ),
    Mutante(
        "modulos/programacion/reglas/validacion.py",
        'if equipamiento.get("advertencia"):',
        'if not equipamiento.get("advertencia"):',
        "validacion: equipamiento invertido",
    ),
    Mutante(
        "modulos/programacion/reglas/validacion.py",
        'if posgrado.get("advertencia"):',
        'if not posgrado.get("advertencia"):',
        "validacion: posgrado invertido",
    ),
    Mutante(
        "modulos/programacion/parser_excel_valores.py",
        "if not textoHorario or not isinstance(textoHorario, str):",
        "if not textoHorario and not isinstance(textoHorario, str):",
        "horario: or por and",
    ),
    Mutante(
        "modulos/programacion/parser_excel_valores.py",
        r'patron = r"(\d{1,2})(?::(\d{2}))?\s*[aA]\s*(\d{1,2})(?::(\d{2}))?"',
        r'patron = r"(\d{2})(?::(\d{2}))?\s*[aA]\s*(\d{2})(?::(\d{2}))?"',
        "horario: exige dos digitos",
    ),
    Mutante(
        "modulos/programacion/parser_excel_valores.py",
        'minutoInicio = coincidencia.group(2) or "00"',
        'minutoInicio = coincidencia.group(2) or "30"',
        "horario: minuto por defecto",
    ),
    Mutante(
        "modulos/programacion/parser_excel_valores.py",
        '"lunes": 1,',
        '"lunes": 2,',
        "dias: lunes equivocado",
    ),
    Mutante(
        "modulos/programacion/parser_excel_valores.py",
        "if alias in lugarNormalizado:",
        "if alias == lugarNormalizado:",
        "locacion: in por igualdad",
    ),
    Mutante(
        "modulos/programacion/parser_excel_valores.py",
        "if isinstance(valor, float) and valor.is_integer():",
        "if isinstance(valor, float) and not valor.is_integer():",
        "celda: float entero invertido",
    ),
    Mutante(
        "modulos/programacion/parser_excel_valores.py",
        r'if re.search(rf"\b{palabra}\b", normalizado):',
        r'if not re.search(rf"\b{palabra}\b", normalizado):',
        "modalidad: busqueda invertida",
    ),
    Mutante(
        "modulos/programacion/parser_excel_valores.py",
        "if isinstance(nombreMateria, str):",
        "if not isinstance(nombreMateria, str):",
        "modalidad: tipo invertido",
    ),
    Mutante(
        "modulos/programacion/parser_excel_valores.py",
        "if valor is None:\n        return None",
        "if valor is not None:\n        return None",
        "celda: none invertido",
    ),
    Mutante(
        "modulos/programacion/parser_excel_valores.py",
        "return resultado if resultado else None",
        "return resultado",
        "celda: vacio no se descarta",
    ),
    Mutante(
        "modulos/programacion/parser_excel_valores.py",
        "diaNormalizado = normalizar_texto(textoDia)",
        "diaNormalizado = textoDia",
        "dias: sin normalizar",
    ),
    Mutante(
        "modulos/programacion/parser_excel_valores.py",
        "lugarNormalizado = normalizar_texto(textoLugar)",
        "lugarNormalizado = textoLugar",
        "locacion: sin normalizar",
    ),
    Mutante(
        "modulos/programacion/parser_excel_valores.py",
        "if valor and isinstance(valor, str) and "
        '"anual" in normalizar_texto(valor):',
        "if valor and isinstance(valor, str) or "
        '"anual" in normalizar_texto(valor):',
        "regimen: and por or",
    ),
    Mutante(
        "modulos/programacion/parser_excel_valores.py",
        "if not valor:\n        return None\n    return str(valor).strip()",
        "if valor:\n        return None\n    return str(valor).strip()",
        "texto de celda: vacio invertido",
    ),
)


def _copiar_proyecto(destino: Path) -> None:
    """Copia el proyecto a un directorio temporal.

    Args:
        destino: Directorio donde se copia el proyecto.
    """
    shutil.copytree(RAIZ, destino, ignore=IGNORAR, dirs_exist_ok=True)


def _aplicar(copia: Path, mutante: Mutante) -> None:
    """Aplica un mutante sobre la copia temporal.

    Args:
        copia: Raiz de la copia temporal.
        mutante: Mutante a aplicar.

    Raises:
        ValueError: Si el texto original no aparece exactamente una vez.
    """
    ruta = copia / mutante.archivo
    texto = ruta.read_text(encoding="utf-8")
    cantidad = texto.count(mutante.original)
    if cantidad != 1:
        raise ValueError(
            f"{mutante.descripcion}: se esperaba una coincidencia y hay "
            f"{cantidad}."
        )
    ruta.write_text(
        texto.replace(mutante.original, mutante.reemplazo, 1),
        encoding="utf-8",
    )


def _restaurar(copia: Path, mutante: Mutante) -> None:
    """Restaura el archivo original en la copia temporal.

    Args:
        copia: Raiz de la copia temporal.
        mutante: Mutante aplicado.
    """
    shutil.copy2(RAIZ / mutante.archivo, copia / mutante.archivo)


def _correr_pruebas(copia: Path) -> subprocess.CompletedProcess[str]:
    """Ejecuta las pruebas dirigidas en la copia temporal.

    Args:
        copia: Raiz de la copia temporal.

    Returns:
        subprocess.CompletedProcess: Resultado de pytest.
    """
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            *PRUEBAS,
            "-q",
            "-o",
            "addopts=",
            "-p",
            "no:cacheprovider",
        ],
        cwd=copia,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def main() -> int:
    """Aplica los mutantes y reporta el puntaje.

    Returns:
        int: 0 si alcanza el objetivo, 1 si queda por debajo.
    """
    parser = argparse.ArgumentParser(description="Mutacion curada del SGA.")
    parser.add_argument(
        "--detalle",
        action="store_true",
        help="Muestra la salida de pytest para los mutantes vivos.",
    )
    opciones = parser.parse_args()
    matados = 0
    vivos = 0
    with tempfile.TemporaryDirectory(prefix="sga_mutacion_") as temporal:
        copia = Path(temporal) / "proyecto"
        _copiar_proyecto(copia)
        for mutante in MUTANTES:
            _aplicar(copia, mutante)
            resultado = _correr_pruebas(copia)
            _restaurar(copia, mutante)
            if resultado.returncode == 0:
                vivos += 1
                print(f"VIVO     {mutante.descripcion}")
                if opciones.detalle:
                    print((resultado.stdout or "")[-800:])
            else:
                matados += 1
                print(f"MATADO   {mutante.descripcion}")
    total = matados + vivos
    puntaje = 0.0 if total == 0 else matados / total * 100
    print(f"\nMutantes: {matados}/{total} muertos ({puntaje:.1f} %)")
    return 0 if puntaje >= OBJETIVO else 1


if __name__ == "__main__":
    raise SystemExit(main())
