"""Indexación de los documentos sintéticos en ChromaDB, para reconstruir la colección desde el JSON."""

import logging
from collections.abc import Sequence
from typing import Any

from agent_framework.openai import OpenAIEmbeddingClient
from chromadb import Collection

from dsc.strategies.chunking import generar_chunks

logger = logging.getLogger(__name__)


async def indexar_documentos(documentos: Sequence[dict[str, Any]], coleccion: Collection,
                             cliente_embeddings: OpenAIEmbeddingClient) -> int:
    """Genera los chunks, calcula sus embeddings con Azure y los guarda con upsert.

    Borra los chunks que ya no existen (por ejemplo, si cambió la estrategia de chunking), porque upsert no los
    elimina por sí solo. Devuelve el número de chunks de la colección.
    """
    chunks = [chunk for documento in documentos for chunk in generar_chunks(documento)]
    if not chunks:
        raise ValueError("No se generó ningún chunk: revisen los documentos.")

    textos = [chunk["text"] for chunk in chunks]
    vectores = [item.vector for item in await cliente_embeddings.get_embeddings(textos)]
    ids = [chunk["id"] for chunk in chunks]

    obsoletos = sorted(set(coleccion.get(include=[])["ids"]) - set(ids))
    if obsoletos:
        coleccion.delete(ids=obsoletos)
        logger.info("Se eliminaron %d chunks que ya no existen: %s", len(obsoletos), obsoletos)

    coleccion.upsert(ids=ids, documents=textos, metadatas=[c["metadata"] for c in chunks], embeddings=vectores)
    return coleccion.count()
