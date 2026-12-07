"""Colección de ChromaDB del proyecto (base vectorial local)."""

from typing import Any

import chromadb
from chromadb import Collection

from dsc.config import cargar_config
from dsc.constants.common import PROJECT_ROOT
from dsc.constants.telemetria import ESPACIO_DISTANCIA


def abrir_coleccion(config: dict[str, Any] | None = None) -> Collection:
    """Abre (o crea vacía) la colección indicada en config/rag.yaml.

    embedding_function=None: los vectores se generan con Azure (text-embedding-3-small), no con el modelo de ChromaDB.
    """
    config = config or cargar_config("rag")
    cliente = chromadb.PersistentClient(path=str(PROJECT_ROOT / config["path_db"]))
    return cliente.get_or_create_collection(
        name=config["nombre_coleccion"],
        embedding_function=None,
        configuration={"hnsw": {"space": ESPACIO_DISTANCIA}},
    )
