"""Ejecución del agente con aprobación humana de las Tools con efecto real.

Cuando el modelo pide una Tool marcada con approval_mode, Agent Framework no la ejecuta: devuelve una solicitud
de aprobación en respuesta.user_input_requests. Aquí cada solicitud se decide (primero la política automática,
luego una persona mediante `decidir`) y la decisión se devuelve al agente en la misma sesión, que ejecuta la Tool
solo si fue aprobada. Cada decisión queda en un span hitl.approval.

`decidir` es una función que recibe la solicitud y devuelve True (aprobar) o False (rechazar); puede ser
asíncrona. Así la misma lógica sirve en el notebook (decisor_consola), en una interfaz con botones o en la
evaluación (aprobar_siempre). Sin aprobador, toda solicitud que la política no apruebe se rechaza: una Tool con
efecto real nunca se ejecuta sin aprobación.
"""

import inspect
import time
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

from agent_framework import Agent, AgentResponse, AgentSession, Message

from dsc.constants.aprobacion import (
    APROBADOR_POR_DEFECTO,
    MAX_RONDAS_APROBACION,
    MOTIVO_APROBADA_POR_PERSONA,
    MOTIVO_LIMITE_RONDAS,
    MOTIVO_RECHAZADA_POR_PERSONA,
    MOTIVO_SIN_APROBADOR,
)
from dsc.hitl.politica import (
    DecisionAprobacion,
    PoliticaAprobacion,
    SolicitudAprobacion,
)
from dsc.observability.spans import establecer_atributos, span_medido

Decisor = Callable[[SolicitudAprobacion], bool | Awaitable[bool]]


# ---------------------------------------------------------------- decisores

def aprobar_siempre(solicitud: SolicitudAprobacion) -> bool:
    """Aprueba todo. Para pruebas y para la evaluación del Golden Dataset (debe declararse al usarla)."""
    return True


def rechazar_siempre(solicitud: SolicitudAprobacion) -> bool:
    return False


def decisor_consola(solicitud: SolicitudAprobacion) -> bool:
    """Pregunta en el notebook o la terminal. Solo "s" o "si" aprueban."""
    print(f"Confirma el registro antes de continuar.\n{solicitud.descripcion()}")
    respuesta = input("¿Registrar? [s/n]: ")
    return respuesta.strip().lower() in {"s", "si", "sí"}


# ---------------------------------------------------------------- pasos

def solicitudes_pendientes(respuesta: AgentResponse) -> list[SolicitudAprobacion]:
    """Solicitudes de aprobación de Tools que dejó la respuesta (vacía si no hay ninguna)."""
    return [SolicitudAprobacion.desde_contenido(c) for c in respuesta.user_input_requests or []
            if c.type == "function_approval_request"]


def _atributos_solicitud(solicitud: SolicitudAprobacion) -> dict[str, Any]:
    return {"hitl.tool.name": solicitud.tool, "hitl.tool.call_id": solicitud.call_id,
            "hitl.description": solicitud.descripcion(),
            **{f"hitl.tool.input.{clave}": valor for clave, valor in solicitud.argumentos.items()}}


def _atributos_decision(decision: DecisionAprobacion) -> dict[str, Any]:
    return {"hitl.decision": "approved" if decision.aprobada else "rejected",
            "hitl.automatic": decision.automatica,
            "hitl.reason": decision.motivo,
            "hitl.wait_ms": decision.espera_ms,
            "hitl.approver": decision.aprobador}


def registrar_decision(solicitud: SolicitudAprobacion, decision: DecisionAprobacion) -> None:
    """Deja en un span hitl.approval una decisión ya tomada (por ejemplo, el clic en una interfaz)."""
    with span_medido("hitl.approval", atributo_estado="hitl.status", atributo_duracion="hitl.duration_ms",
                     atributos={**_atributos_solicitud(solicitud), **_atributos_decision(decision)}):
        pass


async def decidir_solicitud(solicitud: SolicitudAprobacion, *, politica: PoliticaAprobacion,
                            decidir: Decisor | None) -> DecisionAprobacion:
    """Decide una solicitud dentro del span hitl.approval: primero la política, luego la persona."""
    with span_medido("hitl.approval", atributo_estado="hitl.status", atributo_duracion="hitl.duration_ms",
                     atributos=_atributos_solicitud(solicitud)) as span:
        decision = politica.decision_automatica(solicitud)
        if decision is None and decidir is None:
            decision = DecisionAprobacion(aprobada=False, automatica=True, motivo=MOTIVO_SIN_APROBADOR)
        if decision is None:
            inicio = time.perf_counter()
            aprobada = decidir(solicitud)
            if inspect.isawaitable(aprobada):
                aprobada = await aprobada
            decision = decision_humana(bool(aprobada), espera_ms=(time.perf_counter() - inicio) * 1000,
                                       aprobador=politica.aprobador)
        establecer_atributos(span, _atributos_decision(decision))
        return decision


def decision_humana(aprobada: bool, *, espera_ms: float = 0.0,
                    aprobador: str = APROBADOR_POR_DEFECTO) -> DecisionAprobacion:
    motivo = MOTIVO_APROBADA_POR_PERSONA if aprobada else MOTIVO_RECHAZADA_POR_PERSONA
    return DecisionAprobacion(aprobada=aprobada, automatica=False, motivo=motivo.format(aprobador=aprobador),
                              espera_ms=round(espera_ms, 2), aprobador=aprobador)


async def enviar_decisiones(agente: Agent, sesion: AgentSession,
                            decisiones: Sequence[tuple[SolicitudAprobacion, DecisionAprobacion]]) -> AgentResponse:
    """Devuelve las decisiones al agente en la misma sesión: ejecuta las Tools aprobadas y continúa."""
    contenidos = [s.contenido.to_function_approval_response(d.aprobada) for s, d in decisiones]
    return await agente.run(Message(role="user", contents=contenidos), session=sesion)


# ---------------------------------------------------------------- flujo completo

@dataclass
class ResultadoConAprobacion:
    respuesta: AgentResponse                            # la respuesta final para el cliente
    respuestas: list[AgentResponse] = field(default_factory=list)
    decisiones: list[tuple[SolicitudAprobacion, DecisionAprobacion]] = field(default_factory=list)

    @property
    def usage_details(self) -> dict[str, int]:
        """Tokens sumados de todas las llamadas (el mismo formato que AgentResponse.usage_details)."""
        total: dict[str, int] = {}
        for respuesta in self.respuestas:
            for clave, valor in (getattr(respuesta, "usage_details", None) or {}).items():
                if isinstance(valor, int):
                    total[clave] = total.get(clave, 0) + valor
        return total

    def resumen_decisiones(self) -> list[dict[str, Any]]:
        return [{"tool": s.tool, "argumentos": s.argumentos, "aprobada": d.aprobada,
                 "automatica": d.automatica, "aprobador": d.aprobador, "motivo": d.motivo} for s, d in self.decisiones]


async def run_con_aprobacion(agente: Agent, mensaje: Any, *, sesion: AgentSession,
                             decidir: Decisor | None = None, politica: PoliticaAprobacion | None = None,
                             max_rondas: int = MAX_RONDAS_APROBACION) -> ResultadoConAprobacion:
    """Ejecuta el agente y atiende las solicitudes de aprobación hasta obtener la respuesta final.

    Sin solicitudes de aprobación equivale a `agente.run(mensaje, session=sesion)`.
    """
    politica = politica or PoliticaAprobacion.desde_config()
    respuesta = await agente.run(mensaje, session=sesion)
    resultado = ResultadoConAprobacion(respuesta=respuesta, respuestas=[respuesta])
    for ronda in range(max_rondas + 1):
        pendientes = solicitudes_pendientes(respuesta)
        if not pendientes:
            break
        if ronda == max_rondas:                 # nunca se ejecuta una Tool sin decisión: se rechazan
            decisiones = [(s, DecisionAprobacion(aprobada=False, automatica=True, motivo=MOTIVO_LIMITE_RONDAS))
                          for s in pendientes]
        else:
            decisiones = [(s, await decidir_solicitud(s, politica=politica, decidir=decidir)) for s in pendientes]
        resultado.decisiones.extend(decisiones)
        respuesta = await enviar_decisiones(agente, sesion, decisiones)
        resultado.respuestas.append(respuesta)
    resultado.respuesta = respuesta
    return resultado
