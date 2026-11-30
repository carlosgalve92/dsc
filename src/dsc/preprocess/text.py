from dsc.utils.common import normalizar_texto


def normalizar(t: str) -> str:
    """Minúsculas y sin tildes, para comparar respuestas en la evaluación del RAG."""
    return normalizar_texto(t)
