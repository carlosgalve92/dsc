from typing import Any

from agent_framework import FunctionTool

from dsc.repositorios.creditos import RepositorioCreditos
from dsc.repositorios.solicitudes import RepositorioSolicitudes
from dsc.tools.capacidad_pago import validar_capacidad_pago
from dsc.tools.conocimiento import crear_tool_conocimiento
from dsc.tools.creditos import crear_tool_consulta_credito
from dsc.tools.elegibilidad import crear_tool_elegibilidad
from dsc.tools.registro import (
    RegistroInvocaciones,
    RegistroToolsMiddleware,
    registro_invocaciones,
)
from dsc.tools.simulacion import crear_tool_simulacion
from dsc.tools.solicitudes import crear_tool_registro_solicitud

__all__ = ["RegistroInvocaciones", "RegistroToolsMiddleware", "crear_tools", "registro_invocaciones"]


def crear_tools(*, coleccion: Any, cliente_embeddings: Any,
                repositorio_creditos: RepositorioCreditos,
                repositorio_solicitudes: RepositorioSolicitudes) -> list[FunctionTool]:
    """Devuelve las 6 Tools del proyecto, listas para pasarlas al agente.

    Las Tools que acceden a datos se crean con sus dependencias; validar_capacidad_pago solo calcula.
    Sus ejecuciones las anota RegistroToolsMiddleware (lo agrega get_sdp_cef_agent) en registro_invocaciones.
    """
    return [
        crear_tool_conocimiento(coleccion, cliente_embeddings),
        crear_tool_consulta_credito(repositorio_creditos),
        crear_tool_elegibilidad(repositorio_creditos),
        crear_tool_simulacion(repositorio_creditos),
        validar_capacidad_pago,
        crear_tool_registro_solicitud(repositorio_creditos, repositorio_solicitudes),
    ]
