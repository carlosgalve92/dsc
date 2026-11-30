"""Registro de las Tools que ejecuta el agente, para verificar desde el chat qué se ejecutó y con qué argumentos.

Cada wrapper @tool llama a `registro_invocaciones.registrar(...)` con sus argumentos y su resultado.
"""

import json
from typing import Any


class RegistroInvocaciones:
    """Guarda cada invocación de una Tool (nombre, argumentos y si devolvió un error)."""

    def __init__(self, *, mostrar: bool = True) -> None:
        self.invocaciones: list[dict[str, Any]] = []
        self.mostrar = mostrar

    def registrar(self, nombre: str, argumentos: dict[str, Any], resultado: dict[str, Any]) -> None:
        error = resultado.get("ok") is False
        self.invocaciones.append({"tool": nombre, "argumentos": argumentos, "error": error})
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


# Registro único del proceso: lo usan todas las Tools y lo lee la evaluación del chat.
registro_invocaciones = RegistroInvocaciones()
