"""Captura de evidencias para el LLM-as-a-Judge y evaluación secuencial del Golden Dataset.

En este agente el RAG es la Tool buscar_conocimiento_soluciones_pago: el modelo decide cuándo buscar y los
fragmentos le llegan como resultado de esa Tool. Por eso los retrieved_contexts de un caso son los fragmentos
que esa Tool devolvió durante la ejecución del caso, tomados del registro de invocaciones.
"""

from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime
from typing import Any

import pandas as pd
from agent_framework import Agent

from dsc.constants.evaluation import DIMENSIONES_JUEZ, NOMBRE_TOOL_RAG
from dsc.evaluation.chat import texto_respuesta
from dsc.evaluation.juez import construir_paquete, evaluar_caso, validar_golden_dataset
from dsc.hitl.aprobacion import Decisor, run_con_aprobacion
from dsc.tools.registro import RegistroInvocaciones, registro_invocaciones


def formatear_fragmento(fragmento: Mapping[str, Any]) -> str:
    return f"Fuente: {fragmento['fuente']} › {fragmento['seccion']}\nContenido: {fragmento['texto']}"


def contextos_recuperados(invocaciones: Sequence[Mapping[str, Any]]) -> list[str] | None:
    """Fragmentos que la Tool del RAG le entregó al agente, sin repetir (el agente puede buscar más de una vez).

    Lista vacía: el RAG no se usó o no devolvió fragmentos. None: hubo búsquedas, pero su resultado no quedó
    registrado, así que no hay evidencia.
    """
    contextos, vistos = [], set()
    for invocacion in invocaciones:
        if invocacion["tool"] != NOMBRE_TOOL_RAG:
            continue
        if "resultado" not in invocacion:
            return None
        for fragmento in invocacion["resultado"].get("fragmentos", []):
            if fragmento["id"] not in vistos:
                vistos.add(fragmento["id"])
                contextos.append(formatear_fragmento(fragmento))
    return contextos


def llamadas_tools(invocaciones: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Tools realmente ejecutadas, en el formato que recibe el juez."""
    return [{"tool_name": inv["tool"], "arguments": inv["argumentos"]} for inv in invocaciones]


async def ejecutar_caso(agente: Agent, pregunta: str,
                        registro: RegistroInvocaciones = registro_invocaciones, *,
                        decidir: Decisor | None = None) -> dict[str, Any]:
    """Envía la pregunta al agente en una sesión nueva y devuelve su respuesta con las evidencias.

    El agente recibe solo la pregunta: nunca la respuesta esperada.
    decidir: aprobador de las Tools que requieren aprobación humana (dsc.hitl). Solo interviene si la política
    de aprobación está activa; en una evaluación debe declararse cuál se usa (por ejemplo, aprobar_siempre).
    """
    inicio = len(registro)
    respuesta = (await run_con_aprobacion(agente, pregunta, sesion=agente.create_session(),
                                          decidir=decidir)).respuesta
    invocaciones = registro.invocaciones_desde(inicio)
    return {
        "actual_answer": texto_respuesta(respuesta),
        "retrieved_contexts": contextos_recuperados(invocaciones),
        "tool_calls": llamadas_tools(invocaciones),
    }


def _mostrar(case_id: str, ejecucion: Mapping[str, Any], evaluacion: Mapping[str, Any] | None,
             error: str | None) -> None:
    print(f"\n{'=' * 100}\n{case_id} | {ejecucion.get('actual_answer')}\n")
    tools = ejecucion.get("tool_calls")
    print("Tools ejecutadas:", [t["tool_name"] for t in tools] if tools is not None else None)
    contextos = ejecucion.get("retrieved_contexts")
    print("Fragmentos recuperados:", len(contextos) if contextos is not None else None)
    if error:
        print("⚠️", error)
    for dimension, detalle in (evaluacion or {}).get("dimensions", {}).items():
        print(f"{dimension}: {detalle['score']} | {detalle['observation']}")


async def evaluar_golden_dataset(
    agente: Agent, juez: Agent, golden_dataset: Sequence[Mapping[str, Any]],
    registro: RegistroInvocaciones = registro_invocaciones, *,
    antes_de_cada_caso: Callable[[], None] | None = None, mostrar: bool = True,
    decidir: Decisor | None = None,
) -> list[dict[str, Any]]:
    """Ejecuta y evalúa los casos uno tras otro (nunca en paralelo).

    Si el agente o el juez fallan en un caso, ese caso queda con su error y los demás continúan; las evidencias
    que no se pudieron capturar quedan en None.
    antes_de_cada_caso: deja los datos en su estado inicial (por ejemplo, vaciar las solicitudes registradas).
    decidir: aprobador de las Tools con aprobación humana, si la política está activa (ver ejecutar_caso).
    Cada resultado guarda también el ground_truth con el que se evaluó (el mismo que recibe el juez), para que
    el registro se pueda auditar aunque después cambie el Golden Dataset.
    """
    resultados = []
    for caso in validar_golden_dataset(golden_dataset):
        if antes_de_cada_caso is not None:
            antes_de_cada_caso()
        ejecucion: dict[str, Any] = {"actual_answer": None, "retrieved_contexts": None, "tool_calls": None}
        evaluacion, error = None, None
        try:
            ejecucion = await ejecutar_caso(agente, caso.query, registro, decidir=decidir)
            evaluacion = await evaluar_caso(juez, caso, ejecucion)
        except Exception as e:  # un caso fallido no debe detener la evaluación de los demás
            etapa = "juez" if ejecucion["actual_answer"] is not None else "agente"
            error = f"Falló el {etapa}: {type(e).__name__}: {e}"

        resultados.append({
            "case_id": caso.case_id, "query": caso.query,
            "ground_truth": construir_paquete(caso, ejecucion)["ground_truth"],
            "fecha_utc": datetime.now(UTC).isoformat(timespec="seconds"),
            "respuesta": ejecucion["actual_answer"],
            "retrieved_contexts": ejecucion["retrieved_contexts"], "tool_calls": ejecucion["tool_calls"],
            "evaluacion": evaluacion, "error": error,
        })
        if mostrar:
            _mostrar(caso.case_id, ejecucion, evaluacion, error)
    return resultados


def tabla_evaluaciones(resultados: Sequence[Mapping[str, Any]]) -> pd.DataFrame:
    """Una fila por caso y dimensión: applicable, score y observación del juez."""
    filas = []
    for resultado in resultados:
        dimensiones = (resultado.get("evaluacion") or {}).get("dimensions", {})
        for dimension in DIMENSIONES_JUEZ:
            detalle = dimensiones.get(dimension, {})
            filas.append({
                "case_id": resultado["case_id"], "dimension": dimension,
                "applicable": detalle.get("applicable"), "score": detalle.get("score"),
                "observation": detalle.get("observation", resultado.get("error")),
            })
    return pd.DataFrame(filas).astype({"score": "Int64"})     # Int64: los null se ven como <NA>, no como NaN


def matriz_puntuaciones(resultados: Sequence[Mapping[str, Any]]) -> pd.DataFrame:
    """Puntuaciones en una matriz caso × dimensión (vacío = null: no aplica o evidencia insuficiente)."""
    tabla = tabla_evaluaciones(resultados)
    return (tabla.pivot(index="case_id", columns="dimension", values="score")
            .reindex(index=list(dict.fromkeys(tabla["case_id"])), columns=list(DIMENSIONES_JUEZ)))
