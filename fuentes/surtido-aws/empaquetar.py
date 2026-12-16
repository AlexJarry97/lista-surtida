"""Genera el texto de index.py para CloudFormation sin copiar directorios completos."""

import ast
import base64
import hashlib
import io
import json
import re
import zipfile
from pathlib import Path

from lista import PUBLICOS


BASE = Path(__file__).resolve().parent
SITIO = BASE.parent / "surtido"
CSV_SHA256 = "10a55610240feb306d1517bedea21c2899b3f5140218bf3d57913b100434083c"


def fuente(archivo):
    if not archivo.is_file() or archivo.is_symlink():
        raise ValueError(f"Revisar archivo requerido: {archivo.name}")
    texto = archivo.read_text(encoding="utf-8")
    if not texto.strip():
        raise ValueError(f"Archivo vacío: {archivo.name}")
    return texto


def recurso(nombre):
    texto = fuente(SITIO / nombre)
    if nombre == "demo-shopify.csv":
        if hashlib.sha256(texto.encode()).hexdigest() != CSV_SHA256:
            raise ValueError("La muestra CSV cambió. Revisar su procedencia antes de incluirla.")
    if nombre == "index.html":
        for url in re.findall(r'''\b(?:src|href)=["']([^"']+)["']''', texto):
            if not (url in ("data:,", "https://alexjarry97.github.io/lista-surtida/") or url.startswith("#") or "/" + url in PUBLICOS):
                raise ValueError(f"Referencia fuera de la demo: {url}")
    return texto


def comprimir_web():
    memoria = io.BytesIO()
    with zipfile.ZipFile(memoria, "w") as paquete:
        for ruta in sorted(PUBLICOS):
            entrada = zipfile.ZipInfo("web" + ruta)
            entrada.create_system = 3
            paquete.writestr(entrada, recurso(ruta[1:]), zipfile.ZIP_DEFLATED, compresslevel=9)
    return base64.b64encode(memoria.getvalue()).decode("ascii")


def codigo():
    # ZipFile de CloudFormation crea solo index.py. El lector va como fuente Python
    # normal y únicamente los textos estáticos se comprimen dentro de ese módulo.
    web = comprimir_web()
    lector = fuente(BASE.parent / "surtido-conector" / "catalogo_shopify.py")
    controlador = fuente(BASE / "lista.py")
    cambios = {
        'WEB = Path(__file__).with_name("web")': (
            "import base64, io, zipfile\n"
            f"WEB = zipfile.Path(zipfile.ZipFile(io.BytesIO(base64.b64decode('{web}'))), 'web/')"
        ),
        "        from catalogo_shopify import leer\n": "",
    }
    for original, nuevo in cambios.items():
        if controlador.count(original) != 1:
            raise ValueError("Revisar el ensamblado con lista.py.")
        controlador = controlador.replace(original, nuevo)
    if not any(isinstance(n, ast.FunctionDef) and n.name == "leer" for n in ast.parse(lector).body):
        raise ValueError("El adaptador debe exponer leer().")
    modulo = lector + "\n\n" + controlador
    ast.parse(modulo, filename="index.py", feature_version=(3, 13))
    return modulo


if __name__ == "__main__":
    print(json.dumps({"paths": ["/", *PUBLICOS], "code": codigo()}))
