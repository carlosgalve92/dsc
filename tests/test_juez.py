"""LLM-as-a-Judge: Golden Dataset, paquete del juez, lectura de su JSON y captura de evidencias (sin Azure)."""

import asyncio
import json
from string import Formatter

import pytest
from agent_framework import AgentResponse, Message

from dsc.config import cargar_config
from dsc.constants.evaluation import DIMENSIONES_JUEZ
from dsc.constants.plantillas import PL_JUEZ_PROMPT
from dsc.evaluation.evidencias import (
    contextos_recuperados,
    ejecutar_caso,
    evaluar_golden_dataset,
    llamadas_tools,
    matriz_puntuaciones,
    tabla_evaluaciones,
)
from dsc.evaluation.juez import (
    FormatoSalidaJuez,
    RespuestaJuezInvalida,
    construir_paquete,
    construir_prompt_juez,
    crear_juez,
    evaluar_caso,
    extraer_json,
    interpretar_evaluacion,
    validar_golden_dataset,
)
from dsc.tools.registro import RegistroInvocaciones

CASO = {
    "case_id": "RAG-01",
    "query": "¿Cuánto dura el periodo de gracia?",
    "reference_answer": "Hasta 3 meses.",
    "expected_behavior": "Citar la fuente.",
    "expected_tool_calls": ["buscar_conocimiento_soluciones_pago"],
    "evaluation_dimensions": {"correctness": True, "instruction_following": True,
                              "groundedness": True, "tool_selection": False},
}
FRAGMENTO = {"id": "doc_001_chunk_3", "fuente": "catalogo.pdf", "seccion": "2. Periodo de gracia",
             "categoria": "soluciones_pago", "distancia": 0.2, "texto": "Máximo 3 meses."}


def evaluacion_json(case_id="RAG-01", **cambios):
    dimensiones = {
        "correctness": {"applicable": True, "score": 4, "observation": "Coincide."},
        "instruction_following": {"applicable": True, "score": 3, "observation": "Cita la fuente."},
        "groundedness": {"applicable": True, "score": 4, "observation": "Respaldado."},
        "tool_selection": {"applicable": False, "score": None, "observation": "No aplica"},
    }
    dimensiones.update(cambios)
    return json.dumps({"case_id": case_id, "dimensions": dimensiones})


# ---------------------------------------------------------------- Golden Dataset y paquete
def test_golden_dataset_rechaza_ids_repetidos_y_campos_desconocidos():
    with pytest.raises(ValueError, match="repetidos"):
        validar_golden_dataset([CASO, CASO])
    with pytest.raises(ValueError):
        validar_golden_dataset([{**CASO, "respuesta_del_agente": "no debe estar aquí"}])


def test_paquete_separa_lo_esperado_de_lo_ocurrido():
    ejecucion = {"actual_answer": "3 meses", "retrieved_contexts": [], "tool_calls": [], "otro": 1}
    paquete = construir_paquete(CASO, ejecucion)
    assert set(paquete) == {"case_id", "query", "ground_truth", "actual_execution"}
    assert paquete["ground_truth"]["reference_answer"] == "Hasta 3 meses."
    assert paquete["actual_execution"] == {"actual_answer": "3 meses", "retrieved_contexts": [], "tool_calls": []}


# ---------------------------------------------------------------- respuesta del juez
def test_extraer_json_tolera_bloque_markdown_y_texto_alrededor():
    assert extraer_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert extraer_json('Evaluación:\n{"a": 1}\nFin') == {"a": 1}
    with pytest.raises(RespuestaJuezInvalida):
        extraer_json("Todo correcto")


def test_interpretar_evaluacion_valida():
    evaluacion = interpretar_evaluacion(evaluacion_json(), CASO)
    assert set(evaluacion["dimensions"]) == set(DIMENSIONES_JUEZ)
    assert evaluacion["dimensions"]["tool_selection"]["score"] is None


@pytest.mark.parametrize("texto", [
    evaluacion_json(correctness={"applicable": True, "score": 5, "observation": "Fuera de escala."}),
    evaluacion_json(tool_selection={"applicable": False, "score": 2, "observation": "No aplica"}),
    evaluacion_json(tool_selection={"applicable": True, "score": 4, "observation": "Aplicada sin deber."}),
    evaluacion_json(case_id="TOOL-01"),
    json.dumps({"case_id": "RAG-01", "dimensions": {"correctness": {"applicable": True, "score": 4,
                                                                    "observation": "Faltan dimensiones."}}}),
])
def test_interpretar_evaluacion_rechaza_respuestas_invalidas(texto):
    with pytest.raises(RespuestaJuezInvalida):
        interpretar_evaluacion(texto, CASO)


def test_evidencia_insuficiente_es_score_null_con_applicable_true():
    texto = evaluacion_json(groundedness={"applicable": True, "score": None,
                                          "observation": "Evidencia insuficiente: no hay fragmentos."})
    assert interpretar_evaluacion(texto, CASO)["dimensions"]["groundedness"]["applicable"] is True


class JuezFalso:
    def __init__(self, *respuestas):
        self.respuestas, self.paquetes = list(respuestas), []

    async def run(self, mensaje, options=None):
        self.paquetes.append(json.loads(mensaje))
        self.options = options
        return AgentResponse(messages=[Message(role="assistant", contents=[self.respuestas.pop(0)])])


def test_evaluar_caso_reintenta_si_el_juez_no_devuelve_json():
    juez = JuezFalso("No puedo evaluar.", evaluacion_json())
    evaluacion = asyncio.run(evaluar_caso(juez, CASO, {"actual_answer": "3 meses"}))
    assert evaluacion["case_id"] == "RAG-01" and len(juez.paquetes) == 2
    assert juez.options["response_format"] is FormatoSalidaJuez     # salida estructurada, como en la clase


def test_evaluar_caso_falla_tras_agotar_los_intentos():
    with pytest.raises(RespuestaJuezInvalida):
        asyncio.run(evaluar_caso(JuezFalso("x", "y"), CASO, {"actual_answer": "3 meses"}))


# ---------------------------------------------------------------- evidencias
def registro_con(*invocaciones):
    registro = RegistroInvocaciones(mostrar=False)
    for nombre, argumentos, resultado in invocaciones:
        registro.registrar(nombre, argumentos, resultado)
    return registro


def test_contextos_son_los_fragmentos_que_devolvio_la_tool_rag_sin_repetir():
    registro = registro_con(
        ("buscar_conocimiento_soluciones_pago", {"consulta": "gracia"}, {"ok": True, "fragmentos": [FRAGMENTO]}),
        ("consultar_credito_cliente", {"codigo_credito": "CEF-0002"}, {"ok": True}),
        ("buscar_conocimiento_soluciones_pago", {"consulta": "gracia 2"}, {"ok": True, "fragmentos": [FRAGMENTO]}),
    )
    contextos = contextos_recuperados(registro.invocaciones)
    assert contextos == ["Fuente: catalogo.pdf › 2. Periodo de gracia\nContenido: Máximo 3 meses."]


def test_contextos_vacios_sin_rag_y_none_sin_registro_del_resultado():
    assert contextos_recuperados([]) == []
    sin_resultado = [{"tool": "buscar_conocimiento_soluciones_pago", "argumentos": {}, "error": False}]
    assert contextos_recuperados(sin_resultado) is None


def test_llamadas_tools_en_formato_del_juez():
    registro = registro_con(("simular_cuota", {"plazo_meses": 30}, {"ok": True}))
    assert llamadas_tools(registro.invocaciones) == [{"tool_name": "simular_cuota", "arguments": {"plazo_meses": 30}}]


class AgenteFalso:
    """Ejecuta la Tool del RAG (la registra) y responde; con fallar=True lanza un error."""

    def __init__(self, registro, fallar=False):
        self.registro, self.fallar, self.sesiones = registro, fallar, 0

    def create_session(self):
        self.sesiones += 1
        return object()

    async def run(self, mensaje, session=None):
        if self.fallar:
            raise ConnectionError("Azure no responde")
        self.registro.registrar("buscar_conocimiento_soluciones_pago", {"consulta": mensaje},
                                {"ok": True, "fragmentos": [FRAGMENTO]})
        return AgentResponse(messages=[
            Message(role="assistant", contents=["[Tool results: ...]"], message_id="tool_summary_1"),
            Message(role="assistant", contents=["Hasta 3 meses. Fuente: catálogo."]),
        ])


def test_ejecutar_caso_captura_respuesta_contextos_y_tools_solo_del_caso():
    registro = registro_con(("simular_cuota", {"plazo_meses": 30}, {"ok": True}))     # de un caso anterior
    agente = AgenteFalso(registro)
    ejecucion = asyncio.run(ejecutar_caso(agente, CASO["query"], registro))
    assert ejecucion["actual_answer"] == "Hasta 3 meses. Fuente: catálogo."
    assert [t["tool_name"] for t in ejecucion["tool_calls"]] == ["buscar_conocimiento_soluciones_pago"]
    assert len(ejecucion["retrieved_contexts"]) == 1 and agente.sesiones == 1


def test_evaluar_golden_dataset_es_secuencial_y_un_fallo_no_detiene_los_demas():
    registro = RegistroInvocaciones(mostrar=False)
    caso_2 = {**CASO, "case_id": "RAG-02"}
    reinicios = []
    resultados = asyncio.run(evaluar_golden_dataset(
        AgenteFalso(registro), JuezFalso(evaluacion_json(), "no es json", "tampoco"), [CASO, caso_2], registro,
        antes_de_cada_caso=lambda: reinicios.append(1), mostrar=False,
    ))
    assert [r["case_id"] for r in resultados] == ["RAG-01", "RAG-02"] and len(reinicios) == 2
    assert resultados[0]["error"] is None and resultados[1]["evaluacion"] is None
    assert resultados[1]["error"].startswith("Falló el juez") and resultados[1]["respuesta"]
    assert matriz_puntuaciones(resultados).loc["RAG-01", "correctness"] == 4
    assert len(tabla_evaluaciones(resultados)) == 8
    # cada resultado conserva las expectativas con las que se evaluó, iguales a las que recibió el juez
    assert resultados[0]["ground_truth"] == construir_paquete(CASO, {})["ground_truth"]
    assert resultados[0]["ground_truth"]["reference_answer"] == CASO["reference_answer"]
    assert resultados[0]["fecha_utc"].endswith("+00:00")


def test_si_falla_el_agente_las_evidencias_quedan_en_none():
    registro = RegistroInvocaciones(mostrar=False)
    resultado = asyncio.run(evaluar_golden_dataset(AgenteFalso(registro, fallar=True), JuezFalso(), [CASO],
                                                   registro, mostrar=False))[0]
    assert resultado["respuesta"] is None and resultado["tool_calls"] is None
    assert resultado["error"].startswith("Falló el agente")


def test_prompt_del_juez_se_arma_con_la_plantilla():
    instrucciones = construir_prompt_juez()
    secciones = {campo for _, campo, _, _ in Formatter().parse(PL_JUEZ_PROMPT) if campo}
    assert secciones <= set(cargar_config("juez_prompt"))       # cada sección de la plantilla está en el YAML
    assert instrucciones.lstrip().startswith("ROL:\nActúa como un LLM-as-a-Judge")
    assert all(d in instrucciones for d in DIMENSIONES_JUEZ)
    for nivel in ["4 = cumple plenamente", "3 = observación menor", "2 = cumplimiento parcial",
                  "1 = cumplimiento mínimo", "0 = no cumple"]:      # escala del enunciado, palabra por palabra
        assert nivel in instrucciones
    assert "Responde SOLO un JSON válido" in instrucciones
    assert "RÚBRICA POR DIMENSIÓN:" in instrucciones and "no agregues campos" in instrucciones
    assert '"case_id": "ID_DEL_CASO"' in instrucciones       # las llaves del JSON de ejemplo no rompen format()
    texto = " ".join(instrucciones.split())       # el YAML parte las líneas largas: se comparan sin saltos
    assert "afirmaciones verificables" in texto and "no los penalices en esta dimensión" in texto


def test_el_juez_usa_el_prompt_de_la_plantilla():
    juez = crear_juez(object())
    assert juez.name == "GroundTruthJudge"
    assert juez.default_options["instructions"] == construir_prompt_juez()