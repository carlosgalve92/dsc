"""Registro de las Tools que ejecuta el agente: qué se ejecutó, con qué argumentos y qué devolvió.

El registro lo alimenta `RegistroToolsMiddleware`, un FunctionMiddleware que intercepta cada llamada a una
Tool. Las Tools no saben que se las registra: el control queda fuera de la lógica de negocio.
"""

import json
from collections.abc import Awaitable, Callable
from typing import Any

from agent_framework import FunctionInvocationContext, FunctionMiddleware


class RegistroInvocaciones:
    """Guarda cada invocación de una Tool: nombre, argumentos, resultado y si devolvió un error.

    El resultado se conserva para la evaluación: de él salen los fragmentos que el RAG le entregó al agente.
    """

    def __init__(self, *, mostrar: bool = True) -> None:
        self.invocaciones: list[dict[str, Any]] = []
        self.mostrar = mostrar

    def registrar(self, nombre: str, argumentos: dict[str, Any], resultado: dict[str, Any]) -> None:
        error = resultado.get("ok") is False
        self.invocaciones.append({"tool": nombre, "argumentos": argumentos, "resultado": resultado, "error": error})
        if self.mostrar:
            print(f"[Tool ejecutada] {nombre}({json.dumps(argumentos, ensure_ascii=False, default=str)})"
                  f"{' → error' if error else ''}")

    def desde(self, indice: int) -> list[str]:
        """Nombres de las Tools invocadas a partir de una posición del registro."""
        return [invocacion["tool"] for invocacion in self.invocaciones[indice:]]

    def invocaciones_desde(self, indice: int) -> list[dict[str, Any]]:
        return self.invocaciones[indice:]

    def __len__(self) -> int:
        return len(self.invocaciones)


# Registro único del proceso: lo alimenta el middleware del agente y lo lee la evaluación.
registro_invocaciones = RegistroInvocaciones()


def resultado_como_dict(resultado: Any) -> dict[str, Any]:
    """Convierte la salida de una Tool (texto JSON, o lista de Content con ese texto) en un diccionario."""
    if isinstance(resultado, list):
        resultado = "".join(getattr(item, "text", None) or "" for item in resultado)
    if isinstance(resultado, dict):
        return resultado
    try:
        valor = json.loads(resultado)
    except (TypeError, json.JSONDecodeError):
        return {"ok": None, "texto": str(resultado)}
    return valor if isinstance(valor, dict) else {"ok": None, "valor": valor}


class RegistroToolsMiddleware(FunctionMiddleware):
    """Anota en el registro cada Tool que el agente ejecuta, con sus argumentos y su resultado.

    Si la Tool lanza una excepción, se registra como error y la excepción sigue su curso.
    """

    def __init__(self, registro: RegistroInvocaciones = registro_invocaciones) -> None:
        self.registro = registro

    async def process(self, context: FunctionInvocationContext, call_next: Callable[[], Awaitable[None]]) -> None:
        try:
            await call_next()
        except Exception as error:
            self.registro.registrar(context.function.name, dict(context.arguments),
                                    {"ok": False, "errores": [f"{type(error).__name__}: {error}"]})
            raise
        self.registro.registrar(context.function.name, dict(context.arguments), resultado_como_dict(context.result))
