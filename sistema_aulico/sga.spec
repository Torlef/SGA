# -*- mode: python ; coding: utf-8 -*-

import os


def _datas_templates():
    """Lista las plantillas excluyendo los documentos de contexto."""
    resultado = []
    for root, _, files in os.walk("templates"):
        for nombre in files:
            if nombre == "AGENTS.md":
                continue
            origen = os.path.join(root, nombre)
            relativo = os.path.relpath(origen, "templates")
            destino = os.path.join("templates", os.path.dirname(relativo))
            resultado.append((origen, destino))
    return resultado


block_cipher = None

a = Analysis(
    ['app.py'],
    pathex=[],
    binaries=[],
    datas=[
        *_datas_templates(),
        ('static', 'static'),
        ('alembic.ini', '.'),
        ('data/migrations', 'data/migrations'),
    ],
    hiddenimports=[
        'flask',
        'flask_sqlalchemy',
        'sqlalchemy',
        'alembic',
        'logging.config',
        'openpyxl',
        'waitress',
        'jinja2',
        'werkzeug',
        'markupsafe',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='SGA',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=True,
    version='version_info.txt',
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='SGA',
)
