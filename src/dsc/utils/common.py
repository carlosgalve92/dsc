import json
import unicodedata
from pathlib import Path
from typing import Any

import yaml


def read_yaml(ruta: str | Path) -> dict[str, Any]:
    """Lee un archivo YAML y devuelve su contenido como diccionario."""
    with Path(ruta).open(encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def a_json(resultado: dict[str, Any]) -> str:
    """Las Tools devuelven texto JSON para que el agente lea campos claros."""
    return json.dumps(resultado, ensure_ascii=False, default=str)


def es_entero(valor: object) -> bool:
    """True para int, excluyendo bool (en Python, True es un int)."""
    return isinstance(valor, int) and not isinstance(valor, bool)


def es_numero(valor: object) -> bool:
    """True para int o float, excluyendo bool."""
    return isinstance(valor, int | float) and not isinstance(valor, bool)


def _sin_tildes(texto: str) -> str:
    """Quita las tildes de las vocales: 'reprogramación' → 'reprogramacion'.

    NFD separa cada letra acentuada en la letra base y la marca de acento (categoría 'Mn');
    después se descartan las marcas.
    """
    descompuesto = unicodedata.normalize("NFD", texto)
    return "".join(caracter for caracter in descompuesto if unicodedata.category(caracter) != "Mn")


def normalizar_texto(texto: str) -> str:
    """Forma de comparación: sin espacios en los extremos, en minúsculas y sin tildes."""
    return _sin_tildes(texto.strip().lower())
