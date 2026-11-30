"""Estrategia de compactación del historial y envoltura que registra sus ejecuciones."""

from typing import Any

from agent_framework import (
    EXCLUDED_KEY,
    CharacterEstimatorTokenizer,
    CompactionStrategy,
    Message,
    SummarizationStrategy,
    TokenBudgetComposedStrategy,
    ToolResultCompactionStrategy,
    TruncationStrategy,
)

# Mismas funciones con las que TokenBudgetComposedStrategy cuenta los tokens (no se exportan en agent_framework).
from agent_framework._compaction import annotate_token_counts, included_token_count

from dsc.config import cargar_config
from dsc.constants.plantillas import PL_SUMMARIZE_PROMPT
from dsc.prompts.utils import build_prompt_from_template


def construir_prompt_resumen() -> str:
    """Prompt del resumen a partir de la plantilla y de config/summarize_prompt.yaml."""
    return build_prompt_from_template(cargar_config("summarize_prompt"), plantilla=PL_SUMMARIZE_PROMPT)


def crear_estrategia_compactacion(cliente_resumen: Any,
                                  config: dict[str, Any] | None = None) -> TokenBudgetComposedStrategy:
    """Estrategia por etapas con los parámetros de config/compaction.yaml.

    0. ToolResultCompactionStrategy: resume los resultados de Tools antiguos (son la parte más pesada).
    1. SummarizationStrategy: resume la conversación antigua conservando los datos financieros.
    2. TruncationStrategy (respaldo): elimina grupos antiguos si aún se excede el presupuesto.
    """
    config = config or cargar_config("compaction")
    tokenizer = CharacterEstimatorTokenizer()
    return TokenBudgetComposedStrategy(
        token_budget=config["token_budget"],
        tokenizer=tokenizer,
        strategies=[
            ToolResultCompactionStrategy(
                keep_last_tool_call_groups=config["herramientas"]["keep_last_tool_call_groups"],
            ),
            SummarizationStrategy(
                client=cliente_resumen,
                target_count=config["resumen"]["target_count"],
                threshold=config["resumen"]["threshold"],
                prompt=construir_prompt_resumen(),
            ),
            TruncationStrategy(
                max_n=config["token_budget"],
                compact_to=config["truncacion"]["compact_to"],
                tokenizer=tokenizer,
            ),
        ],
        early_stop=True,  # detenerse en cuanto el historial entre en el presupuesto
    )


class CompactacionConRegistro:
    """Envuelve una estrategia de compactación para dejar evidencia de cada ejecución.

    No cambia el comportamiento de la estrategia. El atributo `turno` lo actualiza quien conduce el chat.
    Además mide, antes de cada llamada al modelo, cuántos tokens tiene el historial que se enviaría, con el
    mismo tokenizador de la estrategia: sirve para elegir `token_budget` en config/compaction.yaml.
    """

    def __init__(self, estrategia: CompactionStrategy, *, mostrar: bool = True) -> None:
        self.estrategia = estrategia
        self.tokenizer = getattr(estrategia, "tokenizer", None) or CharacterEstimatorTokenizer()
        self.turno = 0
        self.mostrar = mostrar
        self.ejecuciones: list[dict[str, int]] = []
        self.mediciones: list[dict[str, int]] = []      # una por llamada al modelo: turno y tokens del historial

    @property
    def requires_client_managed_history(self) -> bool:
        # Las envolturas deben propagar esta capacidad de la estrategia interna (ver CompactionStrategy).
        return getattr(self.estrategia, "requires_client_managed_history", False)

    @staticmethod
    def _incluidos(messages: list[Message]) -> int:
        """Mensajes que se enviarán al modelo (la compactación excluye o reemplaza los demás)."""
        return sum(1 for m in messages if not m.additional_properties.get(EXCLUDED_KEY, False))

    def _tokens(self, messages: list[Message]) -> int:
        annotate_token_counts(messages, tokenizer=self.tokenizer)
        return included_token_count(messages)

    async def __call__(self, messages: list[Message]) -> bool:
        antes, tokens_antes = self._incluidos(messages), self._tokens(messages)
        self.mediciones.append({"turno": self.turno, "tokens": tokens_antes})
        cambio = await self.estrategia(messages)
        if cambio:
            despues, tokens_despues = self._incluidos(messages), self._tokens(messages)
            self.ejecuciones.append({"turno": self.turno, "mensajes_antes": antes, "mensajes_despues": despues,
                                     "tokens_antes": tokens_antes, "tokens_despues": tokens_despues})
            if self.mostrar:
                print(f"[Compactación] turno {self.turno}: {antes} → {despues} mensajes "
                      f"({tokens_antes} → {tokens_despues} tokens) enviados al modelo")
        return cambio

    def tokens_por_turno(self) -> dict[int, int]:
        """Máximo de tokens del historial que vio la estrategia en cada turno."""
        maximos: dict[int, int] = {}
        for medicion in self.mediciones:
            maximos[medicion["turno"]] = max(maximos.get(medicion["turno"], 0), medicion["tokens"])
        return maximos
