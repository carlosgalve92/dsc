"""Clientes de Azure AI Foundry autenticados con Microsoft Entra ID (DefaultAzureCredential, sin API keys)."""

from agent_framework.openai import OpenAIChatClient, OpenAIEmbeddingClient
from azure.identity import DefaultAzureCredential

from dsc.config import ConfiguracionAzure, leer_configuracion_azure


def crear_cliente_chat(configuracion: ConfiguracionAzure | None = None,
                       credential: DefaultAzureCredential | None = None) -> OpenAIChatClient:
    """Cliente del modelo de respuestas (gpt-5.6-luna)."""
    configuracion = configuracion or leer_configuracion_azure()
    return OpenAIChatClient(
        model=configuracion.deployment_llm,
        base_url=configuracion.endpoint,
        credential=credential or DefaultAzureCredential(),
    )


def crear_cliente_embeddings(configuracion: ConfiguracionAzure | None = None,
                             credential: DefaultAzureCredential | None = None) -> OpenAIEmbeddingClient:
    """Cliente del modelo de embeddings (text-embedding-3-small), en el mismo endpoint."""
    configuracion = configuracion or leer_configuracion_azure()
    return OpenAIEmbeddingClient(
        model=configuracion.deployment_embeddings,
        base_url=configuracion.endpoint,
        credential=credential or DefaultAzureCredential(),
    )
