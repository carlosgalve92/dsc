"""Span tool.<nombre> para cada Tool que ejecuta el agente.

Se implementa como FunctionMiddleware, igual que el registro de Tools del Laboratorio 5: envuelve la
ejecución de cualquier Tool, así cada una tiene su propio span sin repetir el mismo bloque en las seis
funciones. Si la Tool llama al RAG, el span rag.retrieval queda anidado dentro de tool.<nombre>.
"""

from collections.abc import Awaitable, Callable
from typing import Any

from agent_framework import FunctionInvocationContext, FunctionMiddleware
from opentelemetry.trace import Span

from dsc.config import cargar_config
from dsc.observability.spans import establecer_atributos, recortar, span_medido
from dsc.tools.registro import resultado_como_dict


def texto_salida(resultado: Any) -> str:
    """Salida de la Tool como texto (las Tools del proyecto devuelven JSON)."""
    if isinstance(resultado, list):
        return "".join(getattr(item, "text", None) or "" for item in resultado)
    return resultado if isinstance(resultado, str) else str(resultado)


def registrar_salida_tool(span: Span, resultado: Any) -> None:
    """Salida recortada, tamaño y, si la Tool devolvió el formato común, su resultado de negocio.

    tool.status indica si la Tool se ejecutó sin excepciones. Un resultado {"ok": false} (por ejemplo, un
    código de crédito inexistente) es una respuesta válida de la Tool: se registra en tool.output.ok y
    tool.output.errores, no como un error de ejecución.
    """
    texto = texto_salida(resultado)
    datos = resultado_como_dict(resultado)
    atributos: dict[str, Any] = {
        "tool.output.text": recortar(texto, cargar_config("telemetria")["max_caracteres_texto"]),
        "tool.output.length": len(texto),
        "tool.output.ok": datos.get("ok") if isinstance(datos.get("ok"), bool) else None,
        "tool.output.errores": datos.get("errores"),
    }
    if isinstance(datos.get("fragmentos"), list):          # Tool que llama al RAG
        atributos["tool.output.results_count"] = len(datos["fragmentos"])
    establecer_atributos(span, atributos)


class TrazasToolsMiddleware(FunctionMiddleware):
    """Crea el span tool.<nombre> con los argumentos, la salida, la duración y el estado de cada Tool."""

    async def process(self, context: FunctionInvocationContext, call_next: Callable[[], Awaitable[None]]) -> None:
        nombre = context.function.name
        argumentos = dict(context.arguments or {})
        atributos = {"tool.name": nombre, **{f"tool.input.{clave}": valor for clave, valor in argumentos.items()}}
        with span_medido(f"tool.{nombre}", atributo_estado="tool.status", atributo_duracion="tool.duration_ms",
                         atributos=atributos) as span:
            await call_next()
            registrar_salida_tool(span, context.result)
