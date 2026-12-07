"""Recuperación por similitud en ChromaDB y consulta al agente con el contexto recuperado (Laboratorio 3).

Desde el Laboratorio 6, cada recuperación se traza con un span rag.retrieval.
"""

from typing import Any

from agent_framework import Agent, AgentSession
from agent_framework.openai import OpenAIEmbeddingClient
from chromadb import Collection
from opentelemetry.trace import Span

from dsc.config import cargar_config
from dsc.constants.telemetria import ESPACIO_DISTANCIA, VECTOR_DB
from dsc.observability.spans import establecer_atributos, recortar, span_medido


def _filtro_categorias(categoria: str | list[str] | None) -> dict[str, Any] | None:
    if categoria is None or categoria == []:
        return None
    if isinstance(categoria, str):
        return {"categoria": categoria}
    if len(categoria) == 1:
        return {"categoria": categoria[0]}
    return {"categoria": {"$in": list(categoria)}}


def _modelo_embeddings(cliente_embeddings: Any) -> str | None:
    """Deployment del cliente de embeddings (text-embedding-3-small), si el cliente lo expone."""
    for atributo in ("model", "model_id"):
        if isinstance(valor := getattr(cliente_embeddings, atributo, None), str):
            return valor
    return None


def _categoria_como_atributo(categoria: str | list[str] | None) -> str | list[str] | None:
    if isinstance(categoria, list | tuple):
        return categoria[0] if len(categoria) == 1 else list(categoria) or None
    return categoria


def registrar_fragmentos(span: Span, fragmentos: list[dict[str, Any]], candidatos: int) -> None:
    """Atributos de los chunks recuperados: IDs, fuentes, secciones, contenido recortado, distancias y similitud.

    La colección usa distancia coseno (ver dsc.rag.create), por eso similitud = 1 - distancia.
    """
    similitudes = [1 - f["distancia"] for f in fragmentos]
    maximo = cargar_config("telemetria")["max_caracteres_chunk"]
    atributos: dict[str, Any] = {
        "rag.retrieval.results_count": len(fragmentos),
        "rag.retrieval.candidates_count": candidatos,        # antes del umbral de distancia, si lo hay
        "rag.chunks.ids": [f["id"] for f in fragmentos],
        "rag.chunks.sources": [str((f["metadata"] or {}).get("fuente", "sin_fuente")) for f in fragmentos],
        "rag.chunks.sections": [str((f["metadata"] or {}).get("seccion", "")) for f in fragmentos],
        "rag.chunks.categories": [str((f["metadata"] or {}).get("categoria", "")) for f in fragmentos],
        "rag.chunks.content": [recortar(f["text"], maximo) for f in fragmentos],   # solo recorte en telemetría
        "rag.chunks.distances": [round(f["distancia"], 4) for f in fragmentos],
        "rag.chunks.similarities": [round(s, 4) for s in similitudes],
    }
    if similitudes:
        atributos["rag.retrieval.similarity.average"] = round(sum(similitudes) / len(similitudes), 4)
        atributos["rag.retrieval.similarity.max"] = round(max(similitudes), 4)
    establecer_atributos(span, atributos)


async def recuperar_fragmentos(
    pregunta: str,
    coleccion: Collection,
    cliente_embeddings: OpenAIEmbeddingClient,
    top_k: int | None = None,
    categoria: str | list[str] | None = None,
    umbral_distancia: float | None = None,
) -> list[dict[str, Any]]:
    """Fragmentos más cercanos a la pregunta. top_k por defecto: el de config/rag.yaml.

    Cada búsqueda queda en un span rag.retrieval (Laboratorio 6) con la consulta, la colección, el filtro,
    top_k, los chunks recuperados, la similitud, la duración y el estado.
    """
    top_k = top_k if top_k is not None else cargar_config("rag")["top_k"]
    atributos = {
        "rag.vector_db": VECTOR_DB,
        "rag.collection": getattr(coleccion, "name", None),
        "rag.distance_metric": ESPACIO_DISTANCIA,
        "rag.embedding_model": _modelo_embeddings(cliente_embeddings),
        "rag.query.text": pregunta,
        "rag.top_k": top_k,
        "rag.filter.category": _categoria_como_atributo(categoria),
        "rag.distance_threshold": umbral_distancia,
    }
    with span_medido("rag.retrieval", atributo_estado="rag.retrieval.status",
                     atributo_duracion="rag.retrieval.duration_ms", atributos=atributos) as span:
        total = coleccion.count()
        span.set_attribute("rag.collection.count", total)
        if total == 0:
            registrar_fragmentos(span, [], 0)
            return []

        embedding = await cliente_embeddings.get_embeddings([pregunta])
        parametros: dict[str, Any] = {
            "query_embeddings": [embedding[0].vector],
            "n_results": min(top_k, total),
            "include": ["documents", "metadatas", "distances"],
        }
        if (filtro := _filtro_categorias(categoria)) is not None:
            parametros["where"] = filtro

        resultados = coleccion.query(**parametros)
        fragmentos = [
            {"id": id_chunk, "text": texto, "metadata": metadatos, "distancia": distancia}
            for id_chunk, texto, metadatos, distancia in zip(
                resultados["ids"][0],
                resultados["documents"][0],
                resultados["metadatas"][0],
                resultados["distances"][0],
                strict=True,
            )
        ]
        candidatos = len(fragmentos)
        if umbral_distancia is not None:
            fragmentos = [f for f in fragmentos if f["distancia"] <= umbral_distancia]
        registrar_fragmentos(span, fragmentos, candidatos)
        return fragmentos


async def preguntar_con_rag(
    pregunta: str,
    agente: Agent,
    coleccion: Collection,
    cliente_embeddings: OpenAIEmbeddingClient,
    categoria: str | list[str] | None = None,
    s: AgentSession | None = None,
) -> dict[str, Any]:
    """Flujo del Laboratorio 3: pregunta → recuperación → contexto → respuesta del agente (sesión opcional `s`)."""
    fragmentos = await recuperar_fragmentos(
        pregunta, coleccion=coleccion, cliente_embeddings=cliente_embeddings,
        categoria=categoria, umbral_distancia=cargar_config("rag")["umbral_distancia"],
    )
    if not fragmentos:
        return {
            "respuesta": "No encontré información relacionada en los documentos disponibles.",
            "fragmentos": [],
        }

    contexto = "\n\n".join(
        f"Fuente: {item['metadata']['fuente']} (sección: {item['metadata']['seccion']})\n"
        f"Título: {item['metadata']['titulo']}\n"
        f"Contenido: {item['text']}"
        for item in fragmentos
    )
    consulta = (
        f"CONTEXTO RECUPERADO:\n{contexto}\n\n"
        f"PREGUNTA:\n{pregunta}\n\n"
        "Responde solo si el contexto sustenta la respuesta. "
        "Si no es suficiente, indícalo explícitamente. "
        "Cita la fuente y la sección utilizadas."
    )
    respuesta = await agente.run(consulta, session=s)
    return {"respuesta": respuesta.text, "fragmentos": fragmentos}
