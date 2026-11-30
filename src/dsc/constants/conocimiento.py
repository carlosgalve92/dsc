from typing import Final

# Categorías de los documentos sintéticos (campo "categoria" de documentos_sinteticos.json) y para qué sirve
# filtrar por cada una. Es la única fuente: CATEGORIAS_VALIDAS y la descripción de la Tool se derivan de aquí.
CATEGORIAS_DOCUMENTOS: Final[dict[str, str]] = {
    "soluciones_pago": "qué es y cómo funciona cada solución",
    "politicas_elegibilidad": "quién califica, capacidad de pago, documentos",
    "procedimientos": "pasos, canales, tiempos, costos, reclamos",
}
CATEGORIAS_VALIDAS: Final[frozenset[str]] = frozenset(CATEGORIAS_DOCUMENTOS)

# Límites de la interfaz de la Tool (no son parámetros de ajuste: esos están en config/rag.yaml).
# TOP_K_MAXIMO protege el presupuesto de tokens de la compactación: con 21 chunks (unos 7 por categoría),
# 4 fragmentos bastan para cubrir una pregunta.
TOP_K_MAXIMO: Final[int] = 4

# Largo mínimo (en caracteres, sin contar los espacios de los extremos) de la consulta de
# buscar_conocimiento_soluciones_pago. Si es menor, la Tool devuelve un error sin calcular el
# embedding ni consultar ChromaDB: una búsqueda vectorial siempre devuelve los chunks más cercanos,
# incluso para "" o "a", y el agente podría responder con fragmentos irrelevantes.
# Es 3 para aceptar consultas cortas pero válidas, como "TEA".
LARGO_MINIMO_CONSULTA: Final[int] = 3

MENSAJE_SERVICIO_NO_DISPONIBLE: Final[str] = (
    "La búsqueda en los documentos no está disponible en este momento. No respondas sobre condiciones "
    "sin el documento: indícalo al cliente y ofrece retomar la consulta más tarde."
)

DESCRIPCION: Final[str] = (
    "Busca en los documentos internos del banco condiciones, requisitos, plazos, tiempos de "
    "respuesta, costos, canales y efectos en el historial de las soluciones de pago. Úsala para TODA pregunta "
    "documental. Filtro opcional por una o varias categorías: "
    + "; ".join(f"'{categoria}' ({uso})" for categoria, uso in CATEGORIAS_DOCUMENTOS.items())
    + ". Si la pregunta abarca varios temas, pasa una lista de categorías en una sola búsqueda."
)
