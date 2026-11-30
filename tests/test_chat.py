from agent_framework import AgentResponse, Message

from dsc.evaluation.chat import normalizar_numeros, problemas_de_argumentos, resumen_repeticiones, texto_respuesta


def test_texto_respuesta_omite_resumen_de_tools():
    respuesta = AgentResponse(messages=[
        Message(role="assistant", contents=['[Tool results: simular_cuota: {"cuota_mensual": 577.4}]'],
                message_id="tool_summary_grupo_1"),
        Message(role="assistant", contents=["La cuota simulada es S/ 577.40."]),
    ])
    assert texto_respuesta(respuesta) == "La cuota simulada es S/ 577.40."
    assert "[Tool results" in respuesta.text          # el problema que se corrige


def test_normalizar_numeros():
    assert "3000" in normalizar_numeros("Ganas S/ 3,000 al mes")


def test_argumentos_esperados():
    invocaciones = [{"tool": "simular_cuota", "argumentos": {"plazo_meses": 30, "codigo_credito": "cef-0002"}}]
    assert problemas_de_argumentos(invocaciones, {"simular_cuota": {"plazo_meses": 30.0,
                                                                     "codigo_credito": "CEF-0002"}}) == []
    assert problemas_de_argumentos(invocaciones, {"simular_cuota": {"plazo_meses": 36}})


def test_resumen_repeticiones():
    import pandas as pd
    resultados = pd.DataFrame([
        {"repeticion": 1, "turno": 1, "prueba": "RAG", "pre_evaluacion": "correcto"},
        {"repeticion": 2, "turno": 1, "prueba": "RAG", "pre_evaluacion": "revisar"},
    ])
    assert resumen_repeticiones(resultados)["porcentaje_correcto"].tolist() == [50.0]


def test_compactacion_mide_tokens_por_turno():
    import asyncio

    from agent_framework import CharacterEstimatorTokenizer, TruncationStrategy

    from dsc.strategies.compaction import CompactacionConRegistro

    estrategia = TruncationStrategy(max_n=10_000, compact_to=9_000, tokenizer=CharacterEstimatorTokenizer())
    compactacion = CompactacionConRegistro(estrategia, mostrar=False)
    mensajes = [Message(role="user", contents=["x" * 400]), Message(role="assistant", contents=["y" * 400])]
    compactacion.turno = 1
    assert asyncio.run(compactacion(mensajes)) is False          # bajo el presupuesto: no compacta
    assert compactacion.tokens_por_turno()[1] > 150               # ≈ 800 caracteres / 4
