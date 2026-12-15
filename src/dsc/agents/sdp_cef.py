"""Copiloto de soluciones de pago de Banco Cuy de Oro para especialistas de negocio (Laboratorios 2 a 6).

El usuario es el especialista de negocio que atiende al cliente (lineamientos del proyecto, 3.1). El rol, las
reglas y el formato están en config/system_prompt.yaml.
"""

from collections.abc import Sequence
from typing import Any

from agent_framework import (
    Agent,
    CompactionStrategy,
    FunctionTool,
    InMemoryHistoryProvider,
)

from dsc.config import cargar_config
from dsc.constants.agente import ID_AGENTE, NOMBRE_AGENTE
from dsc.observability.tools import TrazasToolsMiddleware
from dsc.prompts.utils import build_prompt_from_template
from dsc.tools.registro import (
    RegistroInvocaciones,
    RegistroToolsMiddleware,
    registro_invocaciones,
)

__all__ = ["NOMBRE_AGENTE", "construir_system_prompt", "get_sdp_cef_agent"]


def construir_system_prompt() -> str:
    """System prompt a partir de la plantilla y de config/system_prompt.yaml."""
    return build_prompt_from_template(cargar_config("system_prompt"))


def get_sdp_cef_agent(
    client: Any,
    tools: Sequence[FunctionTool] | None = None,
    compaction_strategy: CompactionStrategy | None = None,
    instructions: str | None = None,
    registro: RegistroInvocaciones = registro_invocaciones,
) -> Agent:
    """
    Crea el agente con memoria de corto plazo, compactación y, opcionalmente, Tools.

    Lleva dos FunctionMiddleware: TrazasToolsMiddleware crea un span tool.<nombre> por cada Tool ejecutada
    (Laboratorio 6) y RegistroToolsMiddleware anota sus argumentos y su resultado en `registro`.
    """
    return Agent(
        client=client,
        id=ID_AGENTE,
        name=NOMBRE_AGENTE,
        instructions=instructions or construir_system_prompt(),
        tools=list(tools or []),
        default_options={"store": False},
        context_providers=[InMemoryHistoryProvider("historial", load_messages=True)],
        compaction_strategy=compaction_strategy,
        middleware=[TrazasToolsMiddleware(), RegistroToolsMiddleware(registro)],
    )
