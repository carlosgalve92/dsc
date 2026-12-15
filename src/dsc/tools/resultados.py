"""Formato común de los resultados de las Tools.

Todas las Tools devuelven un diccionario con la clave "ok":
- Éxito: {"ok": True, ...datos de la Tool...}
- Error: {"ok": False, "errores": ["mensaje para explicar al especialista", ...]}

Las funciones de lógica nunca lanzan excepciones por entradas inválidas: devuelven un error para que el
agente pueda explicarle al especialista qué falta.
"""

from typing import Any


def resultado_ok(**datos: Any) -> dict[str, Any]:
    return {"ok": True, **datos}


def resultado_error(*errores: str) -> dict[str, Any]:
    return {"ok": False, "errores": list(errores)}
