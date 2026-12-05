"""Spans del Laboratorio 6: agent.execution, tool.<nombre> y rag.retrieval, sin Azure ni Application Insights.

Los spans se capturan con el mismo procesador en memoria que usa el notebook (SpansEnMemoria).
"""

import asyncio
import json
import os
import sys
import types
import uuid

import pytest
from agent_framework import (
    BaseChatClient,
    ChatMiddlewareLayer,
    ChatResponse,
    Content,
    FunctionInvocationContext,
    FunctionInvocationLayer,
    Message,
    tool,
)
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.trace import StatusCode

from dsc import config
from dsc.agents.sdp_cef import NOMBRE_AGENTE, get_sdp_cef_agent
from dsc.config import ConfiguracionInsights, cargar_config
from dsc.observability import configuracion
from dsc.observability.agente import ejecutar_agente
from dsc.observability.inspeccion import SpansEnMemoria
from dsc.observability.spans import registrar_tokens, span_medido, valor_atributo
from dsc.observability.tools import TrazasToolsMiddleware
from dsc.rag.search import recuperar_fragmentos
from dsc.tools import conocimiento
from dsc.tools.creditos import crear_tool_consulta_credito
from dsc.tools.registro import RegistroInvocaciones

_MEMORIA = SpansEnMemoria()


@pytest.fixture(scope="session", autouse=True)
def proveedor_de_trazas():
    """OpenTelemetry solo admite un TracerProvider por proceso: se configura una vez para todos los tests."""
    proveedor = TracerProvider()
    proveedor.add_span_processor(_MEMORIA.procesador)
    trace.set_tracer_provider(proveedor)
    return proveedor


@pytest.fixture
def memoria() -> SpansEnMemoria:
    _MEMORIA.limpiar()
    return _MEMORIA


def desciende_de(memoria, span, ancestro) -> bool:
    """True si `ancestro` está en la cadena de padres de `span` (entre medio puede haber spans automáticos)."""
    por_id = {s.context.span_id: s for s in memoria.exportador.get_finished_spans()}
    while span.parent is not None:
        if span.parent.span_id == ancestro.context.span_id:
            return True
        span = por_id.get(span.parent.span_id)
        if span is None:
            return False
    return False


def unico(memoria, nombre):
    spans = [s for s in memoria.exportador.get_finished_spans() if s.name == nombre]
    assert len(spans) == 1, [s.name for s in memoria.exportador.get_finished_spans()]
    return spans[0]


# ---------------------------------------------------------------- patrón común

def test_span_medido_registra_atributos_comunes_estado_y_duracion(memoria):
    with span_medido("tool.prueba", atributo_estado="tool.status", atributo_duracion="tool.duration_ms",
                     atributos={"tool.input.codigo": "CEF-0002", "tool.input.vacio": None}):
        pass
    span = unico(memoria, "tool.prueba")
    assert span.attributes["gen_ai.agent.name"] == NOMBRE_AGENTE
    assert span.attributes["gen_ai.agent.id"] == NOMBRE_AGENTE
    assert span.attributes["course.team"] == cargar_config("telemetria")["team_id"]
    assert span.attributes["tool.status"] == "success"
    assert span.attributes["tool.duration_ms"] >= 0
    assert span.attributes["tool.input.codigo"] == "CEF-0002"
    assert "tool.input.vacio" not in span.attributes          # los None no se registran


def test_span_medido_registra_la_excepcion_y_la_relanza(memoria):
    with pytest.raises(ValueError), span_medido("rag.retrieval", atributo_estado="rag.retrieval.status",
                                                atributo_duracion="rag.retrieval.duration_ms"):
        raise ValueError("ChromaDB no disponible")
    span = unico(memoria, "rag.retrieval")
    assert span.status.status_code == StatusCode.ERROR
    assert span.attributes["rag.retrieval.status"] == "error"
    assert "rag.retrieval.duration_ms" in span.attributes
    assert [e.name for e in span.events] == ["exception"]    # registrada una sola vez


def test_valor_atributo_convierte_a_tipos_de_opentelemetry():
    assert valor_atributo(None) is None
    assert valor_atributo("texto") == "texto"
    assert valor_atributo(["a", "b"]) == ["a", "b"]
    assert valor_atributo([1, 2.5]) == [1.0, 2.5]             # listas homogéneas
    assert valor_atributo({"ok": True}) == '{"ok": true}'
    assert valor_atributo([{"a": 1}, "b"]) == ['{"a": 1}', "b"]


def test_registrar_tokens_solo_si_estan_disponibles(memoria):
    class Respuesta:
        usage_details = {"input_token_count": 120, "output_token_count": 30, "total_token_count": 150}

    with trace.get_tracer("t").start_as_current_span("agent.execution") as span:
        assert registrar_tokens(span, Respuesta()) == {
            "gen_ai.usage.input_tokens": 120, "gen_ai.usage.output_tokens": 30, "agent.tokens.total": 150}
        assert registrar_tokens(span, object()) == {}
    assert unico(memoria, "agent.execution").attributes["agent.tokens.total"] == 150


# ---------------------------------------------------------------- RAG

class EmbeddingsFalsos:
    model = "text-embedding-3-small"

    async def get_embeddings(self, textos):
        return [type("E", (), {"vector": [0.1, 0.2]})() for _ in textos]


class ColeccionFalsa:
    name = "soluciones_pago_te3small_estructura_v1"

    def __init__(self, total=21):
        self.total, self.consultas = total, []

    def count(self):
        return self.total

    def query(self, **parametros):
        self.consultas.append(parametros)
        return {
            "ids": [["doc_001_chunk_3", "doc_002_chunk_1"]],
            "documents": [["Periodo de gracia: hasta 3 meses. " * 40, "Segmentación por días de atraso."]],
            "metadatas": [[{"fuente": "catalogo.pdf", "seccion": "3. Periodo de gracia", "categoria": "soluciones_pago"},
                           {"fuente": "politica.pdf", "seccion": "1. Segmentación", "categoria": "politicas_elegibilidad"}]],
            "distances": [[0.2, 0.4]],
        }


def test_rag_retrieval_registra_consulta_chunks_y_similitud(memoria):
    fragmentos = asyncio.run(recuperar_fragmentos("periodo de gracia", ColeccionFalsa(), EmbeddingsFalsos(),
                                                  top_k=2, categoria=["soluciones_pago"], umbral_distancia=0.3))
    assert [f["id"] for f in fragmentos] == ["doc_001_chunk_3"]     # el umbral descarta el segundo
    a = unico(memoria, "rag.retrieval").attributes
    assert a["rag.vector_db"] == "ChromaDB" and a["rag.collection"] == ColeccionFalsa.name
    assert a["rag.embedding_model"] == "text-embedding-3-small"
    assert a["rag.query.text"] == "periodo de gracia" and a["rag.top_k"] == 2
    assert a["rag.filter.category"] == "soluciones_pago" and a["rag.distance_threshold"] == 0.3
    assert a["rag.retrieval.candidates_count"] == 2 and a["rag.retrieval.results_count"] == 1
    assert list(a["rag.chunks.ids"]) == ["doc_001_chunk_3"]
    assert list(a["rag.chunks.sources"]) == ["catalogo.pdf"]
    assert list(a["rag.chunks.sections"]) == ["3. Periodo de gracia"]
    assert list(a["rag.chunks.similarities"]) == [0.8]                # coseno: 1 - distancia
    assert a["rag.retrieval.similarity.average"] == 0.8 and a["rag.retrieval.similarity.max"] == 0.8
    maximo = cargar_config("telemetria")["max_caracteres_chunk"]
    assert len(a["rag.chunks.content"][0]) == maximo + 1             # recortado en la telemetría…
    assert len(fragmentos[0]["text"]) > maximo                        # …pero no en el RAG
    assert a["rag.retrieval.status"] == "success" and a["rag.retrieval.duration_ms"] >= 0


def test_rag_retrieval_con_coleccion_vacia(memoria):
    assert asyncio.run(recuperar_fragmentos("tasa", ColeccionFalsa(total=0), EmbeddingsFalsos())) == []
    a = unico(memoria, "rag.retrieval").attributes
    assert a["rag.collection.count"] == 0 and a["rag.retrieval.results_count"] == 0
    assert "rag.retrieval.similarity.average" not in a


# ---------------------------------------------------------------- Tools

async def ejecutar_con_middleware(middleware, herramienta, argumentos):
    contexto = FunctionInvocationContext(function=herramienta, arguments=argumentos)

    async def call_next():
        contexto.result = await herramienta.invoke(arguments=argumentos)

    await middleware.process(contexto, call_next)
    return contexto.result


def test_tool_span_registra_entrada_salida_y_resultado_de_negocio(memoria, repositorio_creditos):
    herramienta = crear_tool_consulta_credito(repositorio_creditos)
    asyncio.run(ejecutar_con_middleware(TrazasToolsMiddleware(), herramienta, {"codigo_credito": "CEF-0002"}))
    asyncio.run(ejecutar_con_middleware(TrazasToolsMiddleware(), herramienta, {"codigo_credito": "CEF-9999"}))
    encontrado, inexistente = [s.attributes for s in memoria.exportador.get_finished_spans()
                               if s.name == "tool.consultar_credito_cliente"]
    assert encontrado["tool.name"] == "consultar_credito_cliente"
    assert encontrado["tool.input.codigo_credito"] == "CEF-0002"
    assert encontrado["tool.output.ok"] is True and "CEF-0002" in encontrado["tool.output.text"]
    assert encontrado["tool.output.length"] > 0 and encontrado["tool.status"] == "success"
    # Un crédito inexistente es una respuesta válida de la Tool, no una excepción.
    assert inexistente["tool.output.ok"] is False and inexistente["tool.status"] == "success"
    assert "CEF-9999" in inexistente["tool.output.errores"][0]


def test_tool_que_lanza_excepcion_queda_en_error(memoria):
    @tool(name="tool_que_falla")
    def tool_que_falla(valor: str) -> str:
        raise RuntimeError("fallo simulado")

    with pytest.raises(Exception, match="fallo simulado"):
        asyncio.run(ejecutar_con_middleware(TrazasToolsMiddleware(), tool_que_falla, {"valor": "x"}))
    span = unico(memoria, "tool.tool_que_falla")
    assert span.status.status_code == StatusCode.ERROR and span.attributes["tool.status"] == "error"


def test_rag_anidado_dentro_de_la_tool_de_conocimiento(memoria):
    # Con varias categorías, la Tool busca en cada una: un rag.retrieval por categoría, dentro de la Tool
    # (entre medio queda el span automático execute_tool de Agent Framework).
    herramienta = conocimiento.crear_tool_conocimiento(ColeccionFalsa(), EmbeddingsFalsos())
    asyncio.run(ejecutar_con_middleware(
        TrazasToolsMiddleware(), herramienta,
        {"consulta": "periodo de gracia", "categoria": ["soluciones_pago", "procedimientos"]}))
    tool_span = unico(memoria, "tool.buscar_conocimiento_soluciones_pago")
    rag = [s for s in memoria.exportador.get_finished_spans() if s.name == "rag.retrieval"]
    assert len(rag) == 2
    assert all(desciende_de(memoria, s, tool_span) for s in rag)
    assert [s.attributes["rag.filter.category"] for s in rag] == ["soluciones_pago", "procedimientos"]
    assert list(tool_span.attributes["tool.input.categoria"]) == ["soluciones_pago", "procedimientos"]
    assert tool_span.attributes["tool.output.results_count"] == 2      # sin duplicados entre categorías
    # En el desglose de latencias, el tiempo de esta Tool cuenta como RAG y no como Tool.
    latencias = memoria.desglose_latencias({"rag": format(tool_span.context.trace_id, "032x")}).iloc[0]
    assert latencias["busquedas_rag"] == 2 and latencias["tools_sin_rag_ms"] == 0 and latencias["rag_ms"] > 0


# ---------------------------------------------------------------- agente completo

class ClienteFalso(FunctionInvocationLayer, ChatMiddlewareLayer, BaseChatClient):
    """Modelo simulado: pide consultar el crédito y luego responde. Informa el consumo de tokens."""

    model = "gpt-5.6-luna"

    async def _inner_get_response(self, *, messages, stream, options, **kwargs):
        ultimo = list(messages)[-1]
        if ultimo.role == "tool":
            datos = json.loads("".join(getattr(c, "text", "") or "" for c in ultimo.contents if c.type == "function_result")
                               or ultimo.contents[-1].result)
            mensaje = Message(role="assistant", contents=[f"Tu crédito tiene {datos['credito']['dias_atraso']} días de atraso."])
        else:
            mensaje = Message(role="assistant", contents=[Content.from_function_call(
                call_id=str(uuid.uuid4()), name="consultar_credito_cliente", arguments={"codigo_credito": "CEF-0002"})])
        return ChatResponse(messages=[mensaje], response_id=str(uuid.uuid4()),
                            usage_details={"input_token_count": 100, "output_token_count": 20, "total_token_count": 120})


def test_flujo_integrado_agente_tool_en_una_misma_traza(memoria, repositorio_creditos):
    registro = RegistroInvocaciones(mostrar=False)
    agente = get_sdp_cef_agent(client=ClienteFalso(), tools=[crear_tool_consulta_credito(repositorio_creditos)],
                               instructions="Asesor de prueba.", registro=registro)
    sesion = agente.create_session()
    ejecucion = asyncio.run(ejecutar_agente(agente, "¿Cómo está mi crédito CEF-0002?", sesion=sesion,
                                            registro=registro, prueba="flujo integrado"))

    assert "días de atraso" in ejecucion.texto and ejecucion.tools == ["consultar_credito_cliente"]
    assert ejecucion.trace_id and len(ejecucion.trace_id) == 32
    raiz = unico(memoria, "agent.execution")
    a = raiz.attributes
    assert a["gen_ai.agent.name"] == NOMBRE_AGENTE and a["gen_ai.request.model"] == "gpt-5.6-luna"
    # Identificador fijo: el span automático de Agent Framework usa el mismo gen_ai.agent.id.
    assert agente.id == a["gen_ai.agent.id"] == NOMBRE_AGENTE
    invocacion = next(s for s in memoria.spans(ejecucion.trace_id) if s.name.startswith("invoke_agent"))
    assert invocacion.attributes["gen_ai.agent.id"] == NOMBRE_AGENTE
    assert a["agent.input.query"] == "¿Cómo está mi crédito CEF-0002?"
    assert a["agent.output.response"] == ejecucion.texto and a["agent.execution.status"] == "success"
    assert list(a["agent.tools.invoked"]) == ["consultar_credito_cliente"]
    assert a["agent.test.name"] == "flujo integrado"
    if ejecucion.tokens:                       # el framework suma el consumo de las dos llamadas al modelo
        assert a["agent.tokens.total"] == ejecucion.tokens["agent.tokens.total"] > 0

    # La Tool queda dentro de la misma traza, por debajo de agent.execution.
    tool_span = unico(memoria, "tool.consultar_credito_cliente")
    assert format(tool_span.context.trace_id, "032x") == ejecucion.trace_id
    assert desciende_de(memoria, tool_span, raiz)
    tabla = memoria.tabla(ejecucion.trace_id)
    assert tabla.iloc[0]["span"] == "agent.execution" and tabla.iloc[0]["nivel"] == 0
    assert tabla.set_index("span").loc["tool.consultar_credito_cliente", "nivel"] > 0
    assert "└── agent.execution" in memoria.arbol(ejecucion.trace_id)
    assert registro.desde(0) == ["consultar_credito_cliente"]           # el registro del Lab 5 sigue igual
    latencias = memoria.desglose_latencias({"flujo": ejecucion.trace_id}).iloc[0]
    assert latencias["agente_total_ms"] >= latencias["tools_sin_rag_ms"] > 0 and latencias["rag_ms"] == 0

    # La misma sesión conserva la memoria: el segundo turno es otra traza.
    segunda = asyncio.run(ejecutar_agente(agente, "¿Y mi crédito?", sesion=sesion, registro=registro))
    assert segunda.trace_id != ejecucion.trace_id


# ---------------------------------------------------------------- configuración de clase

def test_configurar_telemetria_usa_la_configuracion_de_clase(monkeypatch):

    llamadas = {}

    class ClienteGestion:
        def __init__(self, credential, subscription_id):
            llamadas["gestion"] = {"credential": credential, "subscription_id": subscription_id}
            self.components = self

        def get(self, resource_group_name, resource_name):
            llamadas["componente"] = (resource_group_name, resource_name)
            return types.SimpleNamespace(connection_string="InstrumentationKey=ficticia")

    def use_microsoft_opentelemetry(**kwargs):
        llamadas["otel"] = kwargs

    monkeypatch.setitem(sys.modules, "azure.mgmt.applicationinsights",
                        types.SimpleNamespace(ApplicationInsightsManagementClient=ClienteGestion))
    monkeypatch.setitem(sys.modules, "microsoft.opentelemetry",
                        types.SimpleNamespace(use_microsoft_opentelemetry=use_microsoft_opentelemetry))
    monkeypatch.setitem(configuracion._estado, "configurada", False)
    for variable in configuracion.VARIABLES_OTEL:
        monkeypatch.delenv(variable, raising=False)

    credencial, memoria = object(), SpansEnMemoria()
    configuracion.configurar_telemetria(credencial, ConfiguracionInsights("sub", "rg", "app"),
                                        span_processors=[memoria.procesador])

    assert llamadas["gestion"] == {"credential": credencial, "subscription_id": "sub"}
    assert llamadas["componente"] == ("rg", "app")
    otel = llamadas["otel"]
    assert otel["enable_azure_monitor"] is True and otel["enable_console"] is False
    assert otel["azure_monitor_connection_string"] == "InstrumentationKey=ficticia"
    assert otel["azure_monitor_exporter_credential"] is credencial                 # identidad de Azure, sin keys
    assert otel["instrumentation_options"] == {"agent_framework": {"enabled": True}}
    assert otel["span_processors"] == [memoria.procesador]
    assert all(os.environ[k] == v for k, v in configuracion.VARIABLES_OTEL.items())

    # Una segunda llamada en el mismo kernel no vuelve a inicializar OpenTelemetry.
    llamadas.clear()
    with pytest.warns(UserWarning, match="ya está configurado"):
        configuracion.configurar_telemetria(credencial, ConfiguracionInsights("sub", "rg", "app"))
    assert llamadas == {}


def test_faltan_variables_de_application_insights(monkeypatch):
    monkeypatch.setattr(config, "load_dotenv", lambda *args, **kwargs: None)
    for variable in ("INSIGHTS_SUBSCRIPTION_ID", "INSIGHTS_RESOURCE_GROUP", "INSIGHTS_APP_NAME"):
        monkeypatch.delenv(variable, raising=False)
    with pytest.raises(KeyError, match="INSIGHTS_APP_NAME"):
        config.leer_configuracion_insights()


def test_desglose_cuenta_una_vez_cada_llamada_al_modelo(memoria):
    # Agent Framework y el cliente de OpenAI crean dos spans "chat" anidados por cada llamada al modelo.
    tracer = trace.get_tracer("t")
    with tracer.start_as_current_span("agent.execution") as raiz:
        for _ in range(2):
            with tracer.start_as_current_span("chat gpt-5.6-luna"), tracer.start_as_current_span("chat gpt-5.6-luna"):
                pass
        with tracer.start_as_current_span("rag.retrieval"), tracer.start_as_current_span("embeddings x"):
            pass
    latencias = memoria.desglose_latencias({"p": format(raiz.get_span_context().trace_id, "032x")}).iloc[0]
    assert latencias["llamadas_modelo"] == 2
    exteriores = [s for s in memoria.exportador.get_finished_spans()
                  if s.name.startswith("chat") and s.parent.span_id not in {x.context.span_id for x in memoria.exportador.get_finished_spans() if x.name.startswith("chat")}]
    assert latencias["modelo_ms"] == round(sum(memoria.duracion_ms(s) for s in exteriores), 2)
    assert latencias["busquedas_rag"] == 1 and latencias["rag_embedding_ms"] >= 0
