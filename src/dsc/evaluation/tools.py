"""Pruebas individuales de las Tools: ejecuta su lógica directamente, sin LLM."""

import inspect
import json
from collections.abc import Callable, Sequence
from typing import Any, TypedDict

import pandas as pd


class PruebaTool(TypedDict):
    prueba: str                         # por ejemplo, "1. Entrada válida"
    funcion: Callable[..., Any]         # lógica de la Tool (síncrona o asíncrona)
    entrada: dict[str, Any]
    esperado: str                       # descripción del resultado esperado
    validar: Callable[[dict[str, Any]], bool]


async def ejecutar_pruebas(nombre_tool: str, pruebas: Sequence[PruebaTool]) -> pd.DataFrame:
    """Ejecuta cada prueba y devuelve entrada, resultado esperado, resultado obtenido y evaluación."""
    filas = []
    for prueba in pruebas:
        obtenido = prueba["funcion"](**prueba["entrada"])
        if inspect.isawaitable(obtenido):
            obtenido = await obtenido
        try:
            correcto = bool(prueba["validar"](obtenido))
        except (KeyError, IndexError, TypeError):    # el resultado no tiene la forma esperada
            correcto = False
        filas.append({
            "tool": nombre_tool,
            "prueba": prueba["prueba"],
            "entrada": json.dumps(prueba["entrada"], ensure_ascii=False, default=str),
            "resultado_esperado": prueba["esperado"],
            "resultado_obtenido": json.dumps(obtenido, ensure_ascii=False, default=str),
            "evaluacion": "correcto" if correcto else "incorrecto",
        })
    return pd.DataFrame(filas)
