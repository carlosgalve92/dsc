"""Span principal agent.execution: una consulta al agente con su pregunta, respuesta, tokens y duración."""

import time
from dataclasses import dataclass, field
from typing import Any

from agent_framework import Agent, AgentResponse, AgentSession

from dsc.config import cargar_config
from dsc.evaluation.chat import texto_respuesta
from dsc.hitl.aprobacion import Decisor, run_con_aprobacion
from dsc.hitl.politica import PoliticaAprobacion
from dsc.observability.spans import (
    establecer_atributos,
    recortar,
    registrar_tokens,
    span_medido,
    trace_id_de,
)
from dsc.strategies.compaction import CompactacionConRegistro
from dsc.tools.registro import RegistroInvocaciones, registro_invocaciones


@dataclass
class EjecucionTrazada:
    """Resultado de una consulta trazada: lo necesario para documentar la prueba en el notebook."""

    consulta: str
    respuesta: AgentResponse
    texto: str
    trace_id: str | None
    duracion_ms: float
    tools: list[str] = field(default_factory=list)
    tokens: dict[str, int] = field(default_factory=dict)
    compactaciones: int = 0
    aprobaciones: list[dict[str, Any]] = field(default_factory=list)


def _modelo_del_agente(agente: Agent) -> str | None:
    cliente = getattr(agente, "client", None) or getattr(agente, "chat_client", None)
    for atributo in ("model", "model_id"):
        if isinstance(valor := getattr(cliente, atributo, None), str):
            return valor
    return None


async def ejecutar_agente(
    agente: Agent,
    consulta: str,
    *,
    sesion: AgentSession,
    modelo: str | None = None,
    compactacion: CompactacionConRegistro | None = None,
    registro: RegistroInvocaciones = registro_invocaciones,
    prueba: str | None = None,
    decidir: Decisor | None = None,
    politica_aprobacion: PoliticaAprobacion | None = None,
) -> EjecucionTrazada:
    """Envía la consulta al agente dentro del span agent.execution.

    Usa la sesión que se le pase: con la misma sesión se conservan la memoria y la compactación del
    Laboratorio 2. Las Tools (tool.<nombre>) y el RAG (rag.retrieval) quedan como spans hijos, junto con los
    spans automáticos de Agent Framework (invocación del agente, llamadas al modelo y ejecución de Tools).

    modelo: deployment del modelo (gen_ai.request.model); si no se indica, se toma del cliente del agente.
    compactacion: si se pasa, registra si la compactación se ejecutó en este turno y los tokens del historial.
    prueba: nombre de la prueba del notebook, para identificar la traza (agent.test.name).
    decidir: quién aprueba las Tools que requieren aprobación humana (dsc.hitl). Las decisiones quedan como
        spans hitl.approval dentro de esta misma traza. Sin Tools que requieran aprobación no interviene.
    """
    inicio_tools = len(registro)
    inicio_mediciones = len(compactacion.mediciones) if compactacion else 0
    inicio_compactaciones = len(compactacion.ejecuciones) if compactacion else 0
    inicio = time.perf_counter()
    atributos = {
        "gen_ai.agent.id": agente.id,
        "gen_ai.agent.name": agente.name,
        "agent.name": agente.name,
        "gen_ai.request.model": modelo or _modelo_del_agente(agente),
        "agent.input.query": consulta,
        "agent.session.id": getattr(sesion, "session_id", None),
        "agent.test.name": prueba,
    }
    with span_medido("agent.execution", atributo_estado="agent.execution.status",
                     atributo_duracion="agent.execution.duration_ms", atributos=atributos) as span:
        resultado = await run_con_aprobacion(agente, consulta, sesion=sesion, decidir=decidir,
                                             politica=politica_aprobacion)
        respuesta = resultado.respuesta
        texto = texto_respuesta(respuesta)
        aprobaciones = resultado.resumen_decisiones()
        tools = registro.desde(inicio_tools)
        compactaciones = len(compactacion.ejecuciones) - inicio_compactaciones if compactacion else 0
        tokens_historial = [m["tokens"] for m in compactacion.mediciones[inicio_mediciones:]] if compactacion else []
        establecer_atributos(span, {
            "agent.output.response": recortar(texto, cargar_config("telemetria")["max_caracteres_texto"]),
            "agent.output.length": len(texto),
            "agent.tools.invoked": tools,
            "agent.tools.count": len(tools),
            "agent.compaction.enabled": compactacion is not None,
            "agent.compaction.executions": compactaciones if compactacion else None,
            "agent.history.tokens": max(tokens_historial) if tokens_historial else None,
            "agent.approvals.count": len(aprobaciones),
            "agent.approvals.rejected": sum(not a["aprobada"] for a in aprobaciones),
        })
        tokens = registrar_tokens(span, resultado)          # suma los tokens de todas las rondas
        trace_id = trace_id_de(span)

    return EjecucionTrazada(
        consulta=consulta, respuesta=respuesta, texto=texto, trace_id=trace_id,
        duracion_ms=round((time.perf_counter() - inicio) * 1000, 2),
        tools=tools, tokens=tokens, compactaciones=compactaciones, aprobaciones=aprobaciones,
    )


def resumen_ejecucion(ejecucion: EjecucionTrazada) -> dict[str, Any]:
    """Fila para la tabla de pruebas del notebook."""
    return {
        "pregunta": ejecucion.consulta,
        "respuesta": ejecucion.texto,
        "trace_id": ejecucion.trace_id,
        "duracion_ms": ejecucion.duracion_ms,
        "tools": ", ".join(ejecucion.tools) or "—",
        "tokens": ejecucion.tokens or "no informados",
        "compactaciones_en_turno": ejecucion.compactaciones,
        "aprobaciones": [f"{a['tool']}: {'aprobada' if a['aprobada'] else 'rechazada'}"
                         for a in ejecucion.aprobaciones] or "—",
    }
