"""Recuperación por similitud en ChromaDB y consulta al agente con el contexto recuperado (Laboratorio 3)."""

from typing import Any

from agent_framework import Agent, AgentSession
from agent_framework.openai import OpenAIEmbeddingClient
from chromadb import Collection

from dsc.config import cargar_config


def _filtro_categorias(categoria: str | list[str] | None) -> dict[str, Any] | None:
    if categoria is None or categoria == []:
        return None
    if isinstance(categoria, str):
        return {"categoria": categoria}
    if len(categoria) == 1:
        return {"categoria": categoria[0]}
    return {"categoria": {"$in": list(categoria)}}


async def recuperar_fragmentos(
    pregunta: str,
    coleccion: Collection,
    cliente_embeddings: OpenAIEmbeddingClient,
    top_k: int | None = None,
    categoria: str | list[str] | None = None,
    umbral_distancia: float | None = None,
) -> list[dict[str, Any]]:
    """Fragmentos más cercanos a la pregunta. top_k por defecto: el de config/rag.yaml."""
    if coleccion.count() == 0:
        return []
    top_k = top_k if top_k is not None else cargar_config("rag")["top_k"]

    embedding = await cliente_embeddings.get_embeddings([pregunta])
    parametros: dict[str, Any] = {
        "query_embeddings": [embedding[0].vector],
        "n_results": min(top_k, coleccion.count()),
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
    if umbral_distancia is not None:
        fragmentos = [f for f in fragmentos if f["distancia"] <= umbral_distancia]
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
