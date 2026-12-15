"""Aprobación por pasos, para interfaces que se vuelven a ejecutar en cada clic (por ejemplo, Streamlit).

En el notebook, `run_con_aprobacion` espera la decisión dentro de la misma llamada. En Streamlit eso no es
posible: cada clic vuelve a ejecutar el script. Por eso el turno se parte en dos pasos que guardan su estado:

1. `iniciar_turno`: envía la consulta. La regla automática decide lo que pueda; si queda alguna solicitud para
   la persona, el turno se devuelve con `pendientes` (la interfaz muestra su descripción y los botones).
2. `resolver_turno`: recibe las decisiones de los botones, las devuelve al agente en la misma sesión y
   continúa. Si el modelo pide otra Tool que requiere aprobación, el turno vuelve a quedar pendiente.

Trazas: el paso 1 crea el span agent.execution. Los spans del paso 2 (agent.continuation y sus hitl.approval)
se crean más tarde, pero con agent.execution como padre: todo el turno queda en la misma traza. hitl.wait_ms
mide el tiempo real desde que se mostraron los botones hasta el clic.
"""

import time
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any

from agent_framework import Agent, AgentSession
from opentelemetry import context as contexto_otel
from opentelemetry import trace
from opentelemetry.trace import Span, SpanContext

from dsc.config import cargar_config
from dsc.constants.aprobacion import MAX_RONDAS_APROBACION, MOTIVO_LIMITE_RONDAS
from dsc.evaluation.chat import texto_respuesta
from dsc.hitl.aprobacion import (
    ResultadoConAprobacion,
    decision_humana,
    enviar_decisiones,
    registrar_decision,
    solicitudes_pendientes,
)
from dsc.hitl.politica import (
    DecisionAprobacion,
    PoliticaAprobacion,
    SolicitudAprobacion,
)
from dsc.observability.spans import (
    establecer_atributos,
    recortar,
    registrar_tokens,
    span_medido,
    trace_id_de,
)


@dataclass
class TurnoConAprobacion:
    """Estado de un turno entre clics. Se guarda, por ejemplo, en st.session_state."""

    consulta: str
    resultado: ResultadoConAprobacion
    contexto_traza: SpanContext | None = None
    trace_id: str | None = None
    pendientes: list[SolicitudAprobacion] = field(default_factory=list)       # esperan a la persona
    automaticas: list[tuple[SolicitudAprobacion, DecisionAprobacion]] = field(default_factory=list)
    mostradas_en: float | None = None                                           # time.monotonic()
    rondas: int = 0

    @property
    def esperando_aprobacion(self) -> bool:
        return bool(self.pendientes)

    @property
    def texto(self) -> str:
        """Respuesta final para el cliente (vacía mientras espera una aprobación)."""
        return "" if self.esperando_aprobacion else texto_respuesta(self.resultado.respuesta)


@contextmanager
def _dentro_de(contexto: SpanContext | None) -> Iterator[None]:
    """Los spans que se abran aquí cuelgan de `contexto`, aunque ese span ya se haya cerrado."""
    if contexto is None or not contexto.is_valid:
        yield
        return
    token = contexto_otel.attach(trace.set_span_in_context(trace.NonRecordingSpan(contexto)))
    try:
        yield
    finally:
        contexto_otel.detach(token)


async def _atender(agente: Agent, turno: TurnoConAprobacion, *, sesion: AgentSession,
                   politica: PoliticaAprobacion, max_rondas: int) -> None:
    """Decide lo que la regla automática permita; se detiene cuando hace falta una persona o no queda nada."""
    turno.pendientes, turno.automaticas, turno.mostradas_en = [], [], None
    while pendientes := solicitudes_pendientes(turno.resultado.respuesta):
        if turno.rondas >= max_rondas:
            # Límite alcanzado: se rechaza lo pendiente y el turno termina, aunque el modelo vuelva a pedirlo.
            decisiones = [(s, DecisionAprobacion(aprobada=False, automatica=True, motivo=MOTIVO_LIMITE_RONDAS))
                          for s in pendientes]
            for solicitud, decision in decisiones:
                registrar_decision(solicitud, decision)
            await _enviar(agente, turno, decisiones, sesion=sesion)
            return
        decisiones, humanas = [], []
        for solicitud in pendientes:
            decision = politica.decision_automatica(solicitud)
            if decision is None:
                humanas.append(solicitud)
            else:
                decisiones.append((solicitud, decision))
        if humanas:
            turno.pendientes, turno.automaticas, turno.mostradas_en = humanas, decisiones, time.monotonic()
            return
        for solicitud, decision in decisiones:
            registrar_decision(solicitud, decision)
        await _enviar(agente, turno, decisiones, sesion=sesion)


async def _enviar(agente: Agent, turno: TurnoConAprobacion,
                  decisiones: list[tuple[SolicitudAprobacion, DecisionAprobacion]], *, sesion: AgentSession) -> None:
    turno.resultado.decisiones.extend(decisiones)
    respuesta = await enviar_decisiones(agente, sesion, decisiones)
    turno.resultado.respuestas.append(respuesta)
    turno.resultado.respuesta = respuesta
    turno.rondas += 1


def _registrar_estado(span: Span, turno: TurnoConAprobacion, respuestas_previas: int) -> None:
    aprobaciones = turno.resultado.resumen_decisiones()
    establecer_atributos(span, {
        "agent.approvals.pending": len(turno.pendientes),
        "agent.approvals.count": len(aprobaciones),
        "agent.approvals.rejected": sum(not a["aprobada"] for a in aprobaciones),
        "agent.output.response": recortar(turno.texto, cargar_config("telemetria")["max_caracteres_texto"])
        if turno.texto else None,
    })
    nuevas = ResultadoConAprobacion(respuesta=turno.resultado.respuesta,
                                    respuestas=turno.resultado.respuestas[respuestas_previas:])
    registrar_tokens(span, nuevas)                       # tokens de las llamadas hechas en este paso


async def iniciar_turno(agente: Agent, consulta: str, *, sesion: AgentSession,
                        politica: PoliticaAprobacion | None = None,
                        max_rondas: int = MAX_RONDAS_APROBACION) -> TurnoConAprobacion:
    """Paso 1: envía la consulta. Devuelve el turno terminado o esperando la decisión de una persona."""
    politica = politica or PoliticaAprobacion.desde_config()
    atributos = {"gen_ai.agent.id": agente.id, "gen_ai.agent.name": agente.name, "agent.name": agente.name,
                 "agent.input.query": consulta, "agent.session.id": getattr(sesion, "session_id", None),
                 "agent.interface": "streamlit"}
    with span_medido("agent.execution", atributo_estado="agent.execution.status",
                     atributo_duracion="agent.execution.duration_ms", atributos=atributos) as span:
        respuesta = await agente.run(consulta, session=sesion)
        turno = TurnoConAprobacion(
            consulta=consulta, resultado=ResultadoConAprobacion(respuesta=respuesta, respuestas=[respuesta]),
            contexto_traza=span.get_span_context(), trace_id=trace_id_de(span))
        await _atender(agente, turno, sesion=sesion, politica=politica, max_rondas=max_rondas)
        _registrar_estado(span, turno, 0)
    return turno


async def resolver_turno(agente: Agent, turno: TurnoConAprobacion, aprobaciones: Mapping[str | None, bool], *,
                         sesion: AgentSession, politica: PoliticaAprobacion | None = None,
                         max_rondas: int = MAX_RONDAS_APROBACION) -> TurnoConAprobacion:
    """Paso 2: aplica las decisiones de la persona (call_id → aprobada) y continúa el turno."""
    faltantes = [s.call_id for s in turno.pendientes if s.call_id not in aprobaciones]
    if faltantes:
        raise ValueError(f"Faltan decisiones para las solicitudes {faltantes}.")
    politica = politica or PoliticaAprobacion.desde_config()
    espera_ms = (time.monotonic() - turno.mostradas_en) * 1000 if turno.mostradas_en else 0.0
    previas = len(turno.resultado.respuestas)
    with _dentro_de(turno.contexto_traza), span_medido(
            "agent.continuation", atributo_estado="agent.execution.status",
            atributo_duracion="agent.execution.duration_ms",
            atributos={"agent.session.id": getattr(sesion, "session_id", None),
                       "agent.interface": "streamlit"}) as span:
        humanas = [(s, decision_humana(bool(aprobaciones[s.call_id]), espera_ms=espera_ms,
                                       aprobador=politica.aprobador))
                   for s in turno.pendientes]
        for solicitud, decision in [*turno.automaticas, *humanas]:
            registrar_decision(solicitud, decision)
        await _enviar(agente, turno, [*turno.automaticas, *humanas], sesion=sesion)
        await _atender(agente, turno, sesion=sesion, politica=politica, max_rondas=max_rondas)
        _registrar_estado(span, turno, previas)
    return turno


def resumen_turno(turno: TurnoConAprobacion) -> dict[str, Any]:
    """Datos para mostrar debajo de la respuesta: traza y decisiones."""
    return {"trace_id": turno.trace_id, "aprobaciones": turno.resultado.resumen_decisiones()}
