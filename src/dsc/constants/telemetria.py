from typing import Final

# Variables de entorno del recurso compartido de Application Insights (identificadores, no secretos).
VARIABLES_INSIGHTS: Final[tuple[str, ...]] = (
    "INSIGHTS_SUBSCRIPTION_ID",
    "INSIGHTS_RESOURCE_GROUP",
    "INSIGHTS_APP_NAME",
)

# Configuración de OpenTelemetry vista en clase: trazas de GenAI y muestreo de todas las trazas.
VARIABLES_OTEL: Final[dict[str, str]] = {
    "AZURE_EXPERIMENTAL_ENABLE_GENAI_TRACING": "true",
    "OTEL_SEMCONV_STABILITY_OPT_IN": "gen_ai_latest_experimental",
    "OTEL_TRACES_SAMPLER": "always_on",
}

# Base vectorial y métrica de la colección: la similitud 1 - distancia solo es válida con coseno.
VECTOR_DB: Final[str] = "ChromaDB"
ESPACIO_DISTANCIA: Final[str] = "cosine"

# Atributos que se muestran al inspeccionar una traza en el notebook.
PREFIJOS_ATRIBUTOS_PROPIOS: Final[tuple[str, ...]] = ("agent.", "tool.", "rag.", "gen_ai.", "course.")
