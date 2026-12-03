"""Verifica que la configuración, los documentos y las constantes no se desalineen."""

import json
import os
import subprocess
import sys

from dsc.config import cargar_config
from dsc.constants.common import PROJECT_ROOT
from dsc.constants.conocimiento import CATEGORIAS_VALIDAS, DESCRIPCION, TOP_K_MAXIMO
from dsc.rag.search import _filtro_categorias

PREFIJOS_CREDENCIALES = ("AZURE_", "FOUNDRY_", "OPENAI_", "MSI_", "IDENTITY_")


def test_top_k_de_rag_yaml_cabe_en_el_maximo_de_la_tool():
    assert 1 <= cargar_config("rag")["top_k"] <= TOP_K_MAXIMO


def test_categorias_coinciden_con_los_documentos():
    documentos = json.loads((PROJECT_ROOT / "data/in/lab_03/documentos_sinteticos.json").read_text(encoding="utf-8"))
    assert {d["categoria"] for d in documentos} == CATEGORIAS_VALIDAS
    assert all(f"'{c}'" in DESCRIPCION for c in CATEGORIAS_VALIDAS)


def test_compactacion_truncacion_debajo_del_presupuesto():
    config = cargar_config("compaction")
    assert config["truncacion"]["compact_to"] < config["token_budget"]


def test_filtro_de_categorias():
    assert _filtro_categorias(None) is None
    assert _filtro_categorias("procedimientos") == {"categoria": "procedimientos"}
    assert _filtro_categorias(["a", "b"]) == {"categoria": {"$in": ["a", "b"]}}


def test_importar_el_paquete_no_requiere_azure_ni_archivos():
    # En un proceso nuevo y sin variables de Azure ni del modelo: importar no crea clientes ni abre ChromaDB.
    codigo = ("import importlib, pkgutil, dsc\n"
              "[importlib.import_module(m.name) for m in pkgutil.walk_packages(dsc.__path__, 'dsc.')]")
    # Se conservan las variables del sistema operativo (Windows necesita SYSTEMROOT, USERPROFILE, etc. para
    # iniciar asyncio o ubicar la carpeta del usuario) y se quitan las de Azure, Foundry y OpenAI.
    entorno = {k: v for k, v in os.environ.items() if not k.upper().startswith(PREFIJOS_CREDENCIALES)}
    entorno["PYTHONPATH"] = os.pathsep.join(sys.path)
    proceso = subprocess.run([sys.executable, "-c", codigo], env=entorno, capture_output=True, text=True, check=False)
    assert proceso.returncode == 0, proceso.stderr
