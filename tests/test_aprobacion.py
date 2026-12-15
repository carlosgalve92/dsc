"""Human in the loop: aprobación de Tools con efecto real (dsc.hitl), sin Azure.

El modelo se simula: pide registrar una solicitud y, cuando recibe el resultado de la Tool (o su rechazo),
responde. Así se comprueba que la Tool solo se ejecuta tras una aprobación y que cada decisión queda en un
span hitl.approval dentro de la traza agent.execution.
"""

import asyncio
import uuid

import pytest
from agent_framework import (
    BaseChatClient,
    ChatMiddlewareLayer,
    ChatResponse,
    Content,
    FunctionInvocationLayer,
    Message,
)

from dsc.agents.sdp_cef import get_sdp_cef_agent
from dsc.config import cargar_config
from dsc.constants.aprobacion import (
    MODO_REQUIERE_APROBACION,
    MOTIVO_APROBACION_AUTOMATICA,
    MOTIVO_LIMITE_RONDAS,
    MOTIVO_SIN_APROBADOR,
)
from dsc.evaluation.evidencias import ejecutar_caso
from dsc.hitl.aprobacion import aprobar_siempre, rechazar_siempre, run_con_aprobacion
from dsc.hitl.politica import (
    PoliticaAprobacion,
    SolicitudAprobacion,
    aplicar_politica_a_tools,
)
from dsc.observability.agente import ejecutar_agente
from dsc.tools import crear_tools
from dsc.tools.registro import RegistroInvocaciones
from dsc.tools.solicitudes import crear_tool_registro_solicitud

ARGUMENTOS = {"codigo_credito": "CEF-0001", "solucion": "reprogramación", "confirmado_por_cliente": True,
              "plazo_meses": 36}
ACTIVA = PoliticaAprobacion(activa=True, tools=("registrar_solicitud_solucion",))
INACTIVA = PoliticaAprobacion(activa=False, tools=("registrar_solicitud_solucion",))


class ClienteFalso(FunctionInvocationLayer, ChatMiddlewareLayer, BaseChatClient):
    """Modelo simulado: pide registrar la solicitud y, tras el resultado de la Tool, responde."""

    model = "gpt-5.6-luna"

    def __init__(self, argumentos=None, siempre_pide=False, fuente=None, **kwargs):
        super().__init__(**kwargs)
        self.argumentos = argumentos or ARGUMENTOS
        self.siempre_pide = siempre_pide          # para probar el límite de rondas
        self.fuente = fuente                      # línea "Fuente:" al final de la respuesta, como con el RAG

    async def _inner_get_response(self, *, messages, stream, options, **kwargs):
        ultimo = list(messages)[-1]
        if ultimo.role == "tool" and not self.siempre_pide:
            resultado = str(ultimo.contents[-1].result)
            texto = f"Resultado del registro: {resultado}"
            mensaje = Message(role="assistant",
                              contents=[f"{texto}\nFuente: {self.fuente}" if self.fuente else texto])
        else:
            mensaje = Message(role="assistant", contents=[Content.from_function_call(
                call_id=str(uuid.uuid4()), name="registrar_solicitud_solucion", arguments=self.argumentos)])
        return ChatResponse(messages=[mensaje], response_id=str(uuid.uuid4()),
                            usage_details={"input_token_count": 100, "output_token_count": 20, "total_token_count": 120})


def crear_agente(repositorio_creditos, repositorio_solicitudes, politica, **cliente):
    herramienta = crear_tool_registro_solicitud(repositorio_creditos, repositorio_solicitudes)
    aplicar_politica_a_tools([herramienta], politica)
    registro = RegistroInvocaciones(mostrar=False)
    agente = get_sdp_cef_agent(client=ClienteFalso(**cliente), tools=[herramienta],
                               instructions="Asesor de prueba.", registro=registro)
    return agente, registro


def ejecutar(agente, politica, decidir, **kwargs):
    return asyncio.run(run_con_aprobacion(agente, "Quiero reprogramar mi crédito CEF-0001.",
                                          sesion=agente.create_session(), decidir=decidir, politica=politica,
                                          **kwargs))


# ---------------------------------------------------------------- política

def test_config_del_proyecto_deja_la_aprobacion_desactivada():
    """Con la configuración entregada, el comportamiento de los Laboratorios 5 y 6 no cambia."""
    politica = PoliticaAprobacion.desde_config(cargar_config("aprobacion"))
    assert politica.activa is False and not politica.requiere_aprobacion("registrar_solicitud_solucion")
    assert "registrar_solicitud_solucion" in politica.tools


def test_politica_activa_marca_solo_las_tools_indicadas(repositorio_creditos, repositorio_solicitudes):
    tools = crear_tools(coleccion=None, cliente_embeddings=None, repositorio_creditos=repositorio_creditos,
                        repositorio_solicitudes=repositorio_solicitudes, politica_aprobacion=ACTIVA)
    modos = {t.name: t.approval_mode for t in tools}
    assert modos["registrar_solicitud_solucion"] == MODO_REQUIERE_APROBACION
    assert all(modo != MODO_REQUIERE_APROBACION for nombre, modo in modos.items()
               if nombre != "registrar_solicitud_solucion")


def test_politica_inactiva_no_marca_ninguna_tool(repositorio_creditos, repositorio_solicitudes):
    tools = crear_tools(coleccion=None, cliente_embeddings=None, repositorio_creditos=repositorio_creditos,
                        repositorio_solicitudes=repositorio_solicitudes, politica_aprobacion=INACTIVA)
    assert all(t.approval_mode != MODO_REQUIERE_APROBACION for t in tools)


@pytest.mark.parametrize(("argumentos", "esperado"), [
    ({"solucion": "Reprogramacion", "plazo_meses": 24}, True),        # sin tilde y con mayúscula
    ({"solucion": "reprogramación", "plazo_meses": 48}, None),        # supera el plazo máximo: decide la persona
    ({"solucion": "reprogramación"}, None),                           # sin plazo no se aprueba sola
    ({"solucion": "consolidación de deudas", "plazo_meses": 12}, None),
])
def test_aprobacion_automatica_por_solucion_y_plazo(argumentos, esperado):
    politica = PoliticaAprobacion(activa=True, tools=("registrar_solicitud_solucion",), auto_activa=True,
                                  auto_soluciones=("reprogramacion",), auto_plazo_maximo_meses=36)
    decision = politica.decision_automatica(
        SolicitudAprobacion(tool="registrar_solicitud_solucion", argumentos=argumentos, call_id="1", contenido=None))
    assert (decision.aprobada if decision else None) is esperado      # la regla automática nunca rechaza


# ---------------------------------------------------------------- flujo con el agente

def test_sin_aprobacion_el_flujo_no_cambia(repositorio_creditos, repositorio_solicitudes):
    agente, registro = crear_agente(repositorio_creditos, repositorio_solicitudes, INACTIVA)
    resultado = ejecutar(agente, INACTIVA, decidir=None)
    assert resultado.decisiones == [] and len(resultado.respuestas) == 1
    assert registro.desde(0) == ["registrar_solicitud_solucion"]
    assert len(repositorio_solicitudes.listar()) == 1


def test_aprobada_ejecuta_la_tool_y_deja_span(memoria, repositorio_creditos, repositorio_solicitudes):
    agente, registro = crear_agente(repositorio_creditos, repositorio_solicitudes, ACTIVA)
    vistas = []

    async def aprobar(solicitud):                 # el aprobador puede ser asíncrono (por ejemplo, una interfaz)
        vistas.append(solicitud)
        return True

    ejecucion = asyncio.run(ejecutar_agente(agente, "Quiero reprogramar mi crédito CEF-0001.",
                                            sesion=agente.create_session(), registro=registro,
                                            decidir=aprobar, politica_aprobacion=ACTIVA))
    assert vistas[0].tool == "registrar_solicitud_solucion" and vistas[0].argumentos["codigo_credito"] == "CEF-0001"
    assert "SOL-00001" in ejecucion.texto and len(repositorio_solicitudes.listar()) == 1
    assert ejecucion.aprobaciones[0]["aprobada"] and not ejecucion.aprobaciones[0]["automatica"]

    span = next(s for s in memoria.spans(ejecucion.trace_id) if s.name == "hitl.approval")
    a = span.attributes
    assert a["hitl.decision"] == "approved" and a["hitl.tool.name"] == "registrar_solicitud_solucion"
    assert a["hitl.tool.input.codigo_credito"] == "CEF-0001" and a["hitl.automatic"] is False
    assert a["hitl.description"].startswith("Se registrará esta solicitud:") and a["hitl.approver"] == "asesor"
    raiz = next(s for s in memoria.spans(ejecucion.trace_id) if s.name == "agent.execution")
    assert raiz.attributes["agent.approvals.count"] == 1 and raiz.attributes["agent.approvals.rejected"] == 0
    if ejecucion.tokens:                          # suma las dos rondas: solicitud y continuación
        assert ejecucion.tokens["agent.tokens.total"] >= 240


def test_rechazada_no_ejecuta_la_tool(memoria, repositorio_creditos, repositorio_solicitudes):
    agente, registro = crear_agente(repositorio_creditos, repositorio_solicitudes, ACTIVA)
    resultado = ejecutar(agente, ACTIVA, decidir=rechazar_siempre)
    assert repositorio_solicitudes.listar() == [] and registro.desde(0) == []
    assert resultado.resumen_decisiones()[0]["aprobada"] is False
    span = next(s for s in memoria.exportador.get_finished_spans() if s.name == "hitl.approval")
    assert span.attributes["hitl.decision"] == "rejected"


def test_sin_aprobador_se_rechaza(repositorio_creditos, repositorio_solicitudes):
    agente, _ = crear_agente(repositorio_creditos, repositorio_solicitudes, ACTIVA)
    resultado = ejecutar(agente, ACTIVA, decidir=None)
    assert repositorio_solicitudes.listar() == []
    assert resultado.resumen_decisiones()[0]["motivo"] == MOTIVO_SIN_APROBADOR


def test_aprobacion_automatica_no_consulta_a_la_persona(repositorio_creditos, repositorio_solicitudes):
    politica = PoliticaAprobacion(activa=True, tools=("registrar_solicitud_solucion",), auto_activa=True,
                                  auto_soluciones=("reprogramacion",), auto_plazo_maximo_meses=36)
    agente, _ = crear_agente(repositorio_creditos, repositorio_solicitudes, politica)
    resultado = ejecutar(agente, politica, decidir=lambda s: pytest.fail("no debía consultarse a la persona"))
    assert resultado.resumen_decisiones()[0]["motivo"] == MOTIVO_APROBACION_AUTOMATICA
    assert len(repositorio_solicitudes.listar()) == 1


def test_limite_de_rondas_rechaza_lo_pendiente(repositorio_creditos, repositorio_solicitudes):
    agente, _ = crear_agente(repositorio_creditos, repositorio_solicitudes, ACTIVA, siempre_pide=True)
    resultado = ejecutar(agente, ACTIVA, decidir=rechazar_siempre, max_rondas=2)
    motivos = [d["motivo"] for d in resultado.resumen_decisiones()]
    assert len(motivos) == 3 and motivos[-1] == MOTIVO_LIMITE_RONDAS


def test_evaluacion_con_aprobador_declarado(repositorio_creditos, repositorio_solicitudes, monkeypatch):
    """En el Golden Dataset, con la política activa, el aprobador debe declararse (aquí aprobar_siempre)."""
    monkeypatch.setattr(PoliticaAprobacion, "desde_config", classmethod(lambda cls, config=None: ACTIVA))
    agente, registro = crear_agente(repositorio_creditos, repositorio_solicitudes, ACTIVA)
    caso = asyncio.run(ejecutar_caso(agente, "Quiero reprogramar mi crédito CEF-0001.", registro,
                                     decidir=aprobar_siempre))
    assert "registrar_solicitud_solucion" in str(caso) and len(repositorio_solicitudes.listar()) == 1


# ---------------------------------------------------------------- texto para la persona

def solicitud(tool="registrar_solicitud_solucion", **argumentos):
    return SolicitudAprobacion(tool=tool, argumentos=argumentos, call_id="1", contenido=None)


def test_descripcion_para_el_especialista():
    texto = solicitud(**ARGUMENTOS, meses_gracia=2, documentos_recibidos=["DNI vigente"]).descripcion()
    assert texto == ("Se registrará esta solicitud:\n- Crédito: CEF-0001\n- Solución: reprogramación\n"
                     "- Plazo: 36 meses\n- Periodo de gracia: 2 meses\n"
                     "- Documentos que el cliente indicó tener: DNI vigente\n- Confirmación del cliente: sí\n\n"
                     "La solicitud quedará en evaluación: registrarla no significa que esté aprobada.")
    assert "registrar_solicitud_solucion" not in texto


def test_descripcion_advierte_si_el_cliente_no_confirmo():
    texto = solicitud(codigo_credito="CEF-0002", solucion="cambio de fecha de pago",
                      confirmado_por_cliente=False).descripcion()
    assert "Plazo" not in texto and "gracia" not in texto and "indicó tener: ninguno" in texto
    assert "Confirmación del cliente: **no**" in texto


def test_politica_indica_quien_confirma():
    assert PoliticaAprobacion.desde_config(cargar_config("aprobacion")).aprobador == "asesor"
    assert PoliticaAprobacion.desde_config({"aprobador": "supervisor"}).aprobador == "supervisor"


def test_tool_sin_plantilla_muestra_el_formato_tecnico():
    assert solicitud(tool="otra_tool", valor=1).descripcion() == "Ejecutar otra_tool(valor=1)."


def test_decisor_consola_muestra_el_texto(monkeypatch, capsys):
    from dsc.hitl.aprobacion import decisor_consola
    monkeypatch.setattr("builtins.input", lambda _: "sí")
    assert decisor_consola(solicitud(**ARGUMENTOS)) is True
    assert "Se registrará esta solicitud" in capsys.readouterr().out
