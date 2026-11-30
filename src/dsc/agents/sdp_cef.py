"""Agente asesor de soluciones de pago de Banco Cuy de Oro (el mismo de los Laboratorios 2, 3 y 4)."""

from collections.abc import Sequence
from typing import Any, Final

from agent_framework import (
    Agent,
    CompactionStrategy,
    FunctionTool,
    InMemoryHistoryProvider,
)

from dsc.config import cargar_config
from dsc.prompts.utils import build_prompt_from_template

NOMBRE_AGENTE: Final[str] = "BancoCuyDeOroAsesorSdP"


def construir_system_prompt() -> str:
    """System prompt a partir de la plantilla y de config/system_prompt.yaml."""
    return build_prompt_from_template(cargar_config("system_prompt"))


def get_sdp_cef_agent(
    client: Any,
    tools: Sequence[FunctionTool] | None = None,
    compaction_strategy: CompactionStrategy | None = None,
    instructions: str | None = None,
) -> Agent:
    """
    Crea el agente con memoria de corto plazo, compactación y, opcionalmente, Tools.
    """
    return Agent(
        client=client,
        name=NOMBRE_AGENTE,
        instructions=instructions or construir_system_prompt(),
        tools=list(tools or []),
        default_options={"store": False},
        context_providers=[InMemoryHistoryProvider("historial", load_messages=True)],
        compaction_strategy=compaction_strategy,
    )
