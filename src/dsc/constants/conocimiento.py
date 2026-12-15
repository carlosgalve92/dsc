from typing import Final

# Categorías de los documentos sintéticos (campo "categoria" de documentos_sinteticos.json) y para qué sirve
# filtrar por cada una. Es la única fuente: CATEGORIAS_VALIDAS y la descripción de la Tool se derivan de aquí.
CATEGORIAS_DOCUMENTOS: Final[dict[str, str]] = {
    "soluciones_pago": "qué es y cómo funciona cada solución",
    "politicas_elegibilidad": "quién califica, capacidad de pago, documentos requeridos",
    "procedimientos": "pasos, canales, tiempos de respuesta, costos, efectos en el historial crediticio, reclamos "
                      "(no incluye los documentos requeridos)",
}
CATEGORIAS_VALIDAS: Final[frozenset[str]] = frozenset(CATEGORIAS_DOCUMENTOS)

# Límites de la interfaz de la Tool (no son parámetros de ajuste: esos están en config/rag.yaml).
# TOP_K_MAXIMO protege el presupuesto de tokens de la compactación: con 21 chunks (unos 7 por categoría),
# 4 fragmentos bastan para cubrir una pregunta. Con varias categorías se recuperan top_k_por_categoria
# (config/rag.yaml) por cada una: con 3 por categoría son 6 fragmentos para 2 categorías y 9 para las 3.
# El margen de 3 por categoría ayuda a que una pregunta que mezcla documentos requeridos y tiempos de respuesta
# recupere también la sección «Documentos requeridos» de la política.
TOP_K_MAXIMO: Final[int] = 4

# Largo mínimo (en caracteres, sin contar los espacios de los extremos) de la consulta de
# buscar_conocimiento_soluciones_pago. Si es menor, la Tool devuelve un error sin calcular el
# embedding ni consultar ChromaDB: una búsqueda vectorial siempre devuelve los chunks más cercanos,
# incluso para "" o "a", y el agente podría responder con fragmentos irrelevantes.
# Es 3 para aceptar consultas cortas pero válidas, como "TEA".
LARGO_MINIMO_CONSULTA: Final[int] = 3

MENSAJE_SERVICIO_NO_DISPONIBLE: Final[str] = (
    "La búsqueda en los documentos no está disponible en este momento. No respondas sobre condiciones "
    "sin el documento: indícalo al especialista y ofrece retomar la consulta más tarde."
)

DESCRIPCION: Final[str] = (
    "Busca en los documentos internos del banco condiciones, requisitos, plazos, tiempos de "
    "respuesta, costos, canales y efectos en el historial de las soluciones de pago. Úsala para TODA pregunta "
    "documental. Filtro opcional por una o varias categorías: "
    + "; ".join(f"'{categoria}' ({uso})" for categoria, uso in CATEGORIAS_DOCUMENTOS.items())
    + ". Los documentos requeridos están en politicas_elegibilidad; los tiempos y canales, en procedimientos: si "
    "la pregunta pide documentos y tiempos o canales, pasa las dos categorías. Los documentos requeridos son "
    "comunes a todas las soluciones (el periodo de gracia pide además un sustento): para preguntar por ellos, no nombres la solución en la consulta (ejemplo: "
    "\"¿Qué documentos se requieren para solicitar una solución de pago?\"). Si la pregunta solo pide en qué "
    "consiste una solución o cómo funciona, busca solo en "
    "soluciones_pago. Si abarca varios temas, pasa una lista de categorías en una sola búsqueda: se "
    "recuperan fragmentos de cada categoría. Si no sabes qué categoría corresponde, no filtres. Escribe la "
    "consulta en una frase corta, con las palabras de la consulta y sin los datos del crédito. Ejemplo "
    "correcto: \"¿Cómo funciona el periodo de gracia?\". Ejemplo incorrecto: \"periodo de gracia con 15 días "
    "de atraso: requisitos, costos, historial y canales\"."
)
