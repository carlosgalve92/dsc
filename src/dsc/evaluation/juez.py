"""LLM-as-a-Judge: Golden Dataset, paquete que recibe el juez y lectura de su evaluación.

El juez es un segundo Agent, separado del copiloto: no es una Tool del agente principal. Recibe el Ground Truth
(lo esperado) y la ejecución real (lo ocurrido) como JSON y devuelve una puntuación de 0 a 4, o null, por
cada una de las cuatro dimensiones.
"""

import json
import re
from collections.abc import Mapping, Sequence
from typing import Any

from agent_framework import Agent
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from dsc.config import cargar_config
from dsc.constants.evaluation import DIMENSIONES_JUEZ
from dsc.constants.plantillas import PL_JUEZ_PROMPT
from dsc.prompts.utils import build_prompt_from_template


class DimensionesEvaluadas(BaseModel):
    """Qué dimensiones aplican a un caso (los booleanos de evaluation_dimensions)."""

    model_config = ConfigDict(extra="forbid")

    correctness: bool
    instruction_following: bool
    groundedness: bool
    tool_selection: bool


class CasoGolden(BaseModel):
    """Un caso del Golden Dataset: la pregunta y lo que se espera de la respuesta (Ground Truth)."""

    model_config = ConfigDict(extra="forbid")

    case_id: str = Field(min_length=1)
    query: str = Field(min_length=1)
    reference_answer: str = Field(min_length=1)
    expected_behavior: str = Field(min_length=1)
    expected_tool_calls: list[str]
    evaluation_dimensions: DimensionesEvaluadas


class EvaluacionDimension(BaseModel):
    applicable: bool
    score: int | None = Field(ge=0, le=4)
    observation: str = Field(min_length=1)

    @model_validator(mode="after")
    def _sin_puntuacion_si_no_aplica(self) -> "EvaluacionDimension":
        if not self.applicable and self.score is not None:
            raise ValueError("una dimensión que no aplica debe tener score null")
        return self


class DimensionesJuez(BaseModel):
    model_config = ConfigDict(extra="forbid")

    correctness: EvaluacionDimension
    instruction_following: EvaluacionDimension
    groundedness: EvaluacionDimension
    tool_selection: EvaluacionDimension


class EvaluacionJuez(BaseModel):
    """Formato de salida que se le pide al juez."""

    case_id: str
    dimensions: DimensionesJuez


class _DimensionSalida(BaseModel):
    applicable: bool
    score: int | None
    observation: str


class _DimensionesSalida(BaseModel):
    correctness: _DimensionSalida
    instruction_following: _DimensionSalida
    groundedness: _DimensionSalida
    tool_selection: _DimensionSalida


class FormatoSalidaJuez(BaseModel):
    """Esquema para la salida estructurada (response_format): solo tipos, sin restricciones.

    La escala 0-4 y la coherencia con evaluation_dimensions se validan después con EvaluacionJuez, porque no
    todos los esquemas de salida estructurada aceptan límites numéricos.
    """

    case_id: str
    dimensions: _DimensionesSalida


class RespuestaJuezInvalida(ValueError):
    """El juez devolvió un texto que no es una evaluación válida."""


def validar_golden_dataset(casos: Sequence[Mapping[str, Any]]) -> list[CasoGolden]:
    """Comprueba la estructura de cada caso y que los case_id no se repitan."""
    validados = [CasoGolden.model_validate(caso) for caso in casos]
    ids = [caso.case_id for caso in validados]
    if repetidos := sorted({i for i in ids if ids.count(i) > 1}):
        raise ValueError(f"case_id repetidos en el Golden Dataset: {repetidos}")
    return validados


def construir_paquete(caso: CasoGolden | Mapping[str, Any], ejecucion: Mapping[str, Any]) -> dict[str, Any]:
    """JSON que recibe el juez: el Ground Truth del caso y la ejecución real del agente, por separado."""
    caso = CasoGolden.model_validate(caso)
    return {
        "case_id": caso.case_id,
        "query": caso.query,
        "ground_truth": {
            "reference_answer": caso.reference_answer,
            "expected_behavior": caso.expected_behavior,
            "expected_tool_calls": caso.expected_tool_calls,
            "evaluation_dimensions": caso.evaluation_dimensions.model_dump(),
        },
        "actual_execution": {
            "actual_answer": ejecucion.get("actual_answer"),
            "retrieved_contexts": ejecucion.get("retrieved_contexts"),
            "tool_calls": ejecucion.get("tool_calls"),
        },
    }


def extraer_json(texto: str) -> dict[str, Any]:
    """Lee el JSON del juez aunque venga dentro de un bloque ```json``` o con texto alrededor."""
    limpio = re.sub(r"^```(?:json)?\s*|\s*```$", "", (texto or "").strip())
    try:
        return json.loads(limpio)
    except json.JSONDecodeError:
        inicio, fin = limpio.find("{"), limpio.rfind("}")
        if inicio == -1 or fin <= inicio:
            raise RespuestaJuezInvalida(f"El juez no devolvió JSON: {texto!r}") from None
        try:
            return json.loads(limpio[inicio:fin + 1])
        except json.JSONDecodeError as error:
            raise RespuestaJuezInvalida(f"JSON inválido del juez ({error}): {texto!r}") from None


def interpretar_evaluacion(texto: str, caso: CasoGolden | Mapping[str, Any]) -> dict[str, Any]:
    """Valida la respuesta del juez: estructura, escala 0-4 y coherencia con evaluation_dimensions."""
    caso = CasoGolden.model_validate(caso)
    try:
        evaluacion = EvaluacionJuez.model_validate(extraer_json(texto))
    except ValidationError as error:
        raise RespuestaJuezInvalida(f"Evaluación con formato inválido: {error}") from None

    if evaluacion.case_id != caso.case_id:
        raise RespuestaJuezInvalida(f"El juez evaluó {evaluacion.case_id!r} en lugar de {caso.case_id!r}.")
    esperadas = caso.evaluation_dimensions.model_dump()
    distintas = [d for d in DIMENSIONES_JUEZ if getattr(evaluacion.dimensions, d).applicable != esperadas[d]]
    if distintas:
        raise RespuestaJuezInvalida(f"applicable no coincide con evaluation_dimensions en {distintas}.")
    return evaluacion.model_dump()


def construir_prompt_juez() -> str:
    """Instrucciones del juez a partir de la plantilla PL_JUEZ_PROMPT y de config/juez_prompt.yaml."""
    return build_prompt_from_template(cargar_config("juez_prompt"), plantilla=PL_JUEZ_PROMPT)


def crear_juez(client: Any, instrucciones: str | None = None) -> Agent:
    """Agent evaluador con las instrucciones de construir_prompt_juez(). No guarda historial entre casos."""
    return Agent(
        client=client,
        name=cargar_config("juez_prompt")["nombre"],
        instructions=instrucciones or construir_prompt_juez(),
        default_options={"store": False},
    )


async def evaluar_caso(juez: Agent, caso: CasoGolden | Mapping[str, Any], ejecucion: Mapping[str, Any], *,
                       intentos: int = 2) -> dict[str, Any]:
    """Envía el paquete al juez y devuelve su evaluación validada.

    Se pide salida estructurada (response_format) y, además, se valida el texto devuelto. Si no es una
    evaluación válida, se vuelve a pedir (hasta `intentos` veces) en una llamada nueva.
    """
    paquete = json.dumps(construir_paquete(caso, ejecucion), ensure_ascii=False)
    error: RespuestaJuezInvalida | None = None
    for _ in range(intentos):
        respuesta = await juez.run(paquete, options={"response_format": FormatoSalidaJuez})
        try:
            return interpretar_evaluacion(respuesta.text, caso)
        except RespuestaJuezInvalida as e:
            error = e
    raise error
