"""Utilidades comunes de los spans propios: tracer, atributos, medición de la duración y tokens.

Todos los spans propios (agent.execution, tool.<nombre> y rag.retrieval) siguen el mismo patrón visto en
clase: atributos de identificación, estado success/error, excepción registrada y duración en milisegundos.
`span_medido` reúne ese patrón para no repetir el mismo try/except/finally en cada componente.
"""

import json
import time
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from typing import Any

from opentelemetry import trace
from opentelemetry.trace import Span, Status, StatusCode

from dsc.config import cargar_config
from dsc.constants.agente import ID_AGENTE, NOMBRE_AGENTE
from dsc.utils.common import es_numero


def obtener_tracer() -> trace.Tracer:
    """Tracer de los spans propios. Se obtiene al usarlo, así respeta la configuración hecha después de
    importar el paquete (si OpenTelemetry no está configurado, los spans no se registran y nada falla)."""
    return trace.get_tracer(cargar_config("telemetria")["tracer"])


def recortar(texto: str | None, maximo: int) -> str:
    """Versión recortada de un texto para la telemetría (el texto completo no se modifica)."""
    texto = texto or ""
    return texto if len(texto) <= maximo else texto[:maximo] + "…"


def valor_atributo(valor: Any) -> Any:
    """Convierte un valor a un tipo que OpenTelemetry acepta como atributo, o None si no debe registrarse.

    Se aceptan textos, booleanos, números y listas homogéneas de ellos; el resto se guarda como JSON.
    """
    if valor is None or isinstance(valor, str | bool | int | float):
        return valor
    if isinstance(valor, list | tuple):
        if all(isinstance(v, str) for v in valor) or all(isinstance(v, bool) for v in valor):
            return list(valor)
        if all(es_numero(v) for v in valor):
            return [float(v) for v in valor] if any(isinstance(v, float) for v in valor) else list(valor)
        return [v if isinstance(v, str) else json.dumps(v, ensure_ascii=False, default=str) for v in valor]
    return json.dumps(valor, ensure_ascii=False, default=str)


def establecer_atributos(span: Span, atributos: Mapping[str, Any]) -> None:
    """Asigna los atributos que tienen valor (los None se omiten)."""
    for clave, valor in atributos.items():
        if (convertido := valor_atributo(valor)) is not None:
            span.set_attribute(clave, convertido)


def atributos_comunes() -> dict[str, str]:
    """Identifican el agente (identificador y nombre) y el equipo en el Application Insights compartido."""
    return {"gen_ai.agent.id": ID_AGENTE, "gen_ai.agent.name": NOMBRE_AGENTE,
            "course.team": cargar_config("telemetria")["team_id"]}


@contextmanager
def span_medido(nombre: str, *, atributo_estado: str, atributo_duracion: str,
                atributos: Mapping[str, Any] | None = None) -> Iterator[Span]:
    """Abre un span con los atributos comunes y registra su estado y su duración.

    - Sin excepción: `atributo_estado` = "success".
    - Con excepción: la registra en el span, marca el estado ERROR, `atributo_estado` = "error" y la relanza.
    - Siempre: `atributo_duracion` con la duración en milisegundos.
    """
    inicio = time.perf_counter()
    with obtener_tracer().start_as_current_span(nombre, record_exception=False,
                                                set_status_on_exception=False) as span:
        establecer_atributos(span, {**atributos_comunes(), **(atributos or {})})
        try:
            yield span
        except Exception as exc:
            span.record_exception(exc)
            span.set_status(Status(StatusCode.ERROR, str(exc)))
            span.set_attribute(atributo_estado, "error")
            raise
        else:
            span.set_attribute(atributo_estado, "success")
        finally:
            span.set_attribute(atributo_duracion, round((time.perf_counter() - inicio) * 1000, 2))


def registrar_tokens(span: Span, response: Any) -> dict[str, int]:
    """Función auxiliar del laboratorio: guarda los tokens de `response.usage_details` cuando están disponibles.

    Devuelve los atributos registrados (vacío si el framework no informó el consumo).
    """
    uso = getattr(response, "usage_details", None) or {}
    if not isinstance(uso, dict):
        return {}

    campos = {
        "input_token_count": "gen_ai.usage.input_tokens",
        "output_token_count": "gen_ai.usage.output_tokens",
        "total_token_count": "agent.tokens.total",
    }
    registrados = {}
    for campo, atributo in campos.items():
        valor = uso.get(campo)
        if isinstance(valor, int):
            span.set_attribute(atributo, valor)
            registrados[atributo] = valor
    return registrados


def trace_id_de(span: Span) -> str | None:
    """Trace ID en hexadecimal (32 caracteres), el que se busca en Application Insights."""
    contexto = span.get_span_context()
    return format(contexto.trace_id, "032x") if contexto.is_valid else None
