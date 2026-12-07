"""Lectura centralizada de la configuración: archivos YAML de config/ y variables de entorno.

Nada se lee al importar el paquete: cada función carga lo que necesita cuando se la llama. Los YAML se
guardan en caché; si se edita un archivo durante la sesión, llamar a `recargar_config()`.
"""

import os
from dataclasses import dataclass
from functools import cache
from typing import Any

from dotenv import load_dotenv

from dsc.constants.common import RUTA_CONFIG, RUTA_ENV
from dsc.constants.telemetria import VARIABLES_INSIGHTS
from dsc.utils.common import read_yaml


@cache
def cargar_config(nombre: str) -> dict[str, Any]:
    """Devuelve el contenido de config/<nombre>.yaml (por ejemplo, cargar_config("rag"))."""
    ruta = RUTA_CONFIG / f"{nombre}.yaml"
    if not ruta.exists():
        raise FileNotFoundError(f"No existe el archivo de configuración {ruta}.")
    return read_yaml(ruta)


def recargar_config() -> None:
    """Olvida los YAML leídos para que la próxima llamada vuelva a leerlos del disco."""
    cargar_config.cache_clear()


@dataclass(frozen=True)
class ConfiguracionAzure:
    """Endpoint y deployments de Foundry. La autenticación es con Entra ID: aquí no hay secretos."""

    endpoint: str
    deployment_llm: str
    deployment_embeddings: str


def leer_configuracion_azure() -> ConfiguracionAzure:
    """Carga el .env del proyecto (sin sobrescribir variables ya definidas) y lee la configuración de Azure."""
    load_dotenv(RUTA_ENV)
    faltantes = [v for v in ("FOUNDRY_MODEL_ENDPOINT", "FOUNDRY_MODEL_DEPLOYMENT", "FOUNDRY_EMBEDDING_DEPLOYMENT")
                 if not os.environ.get(v)]
    if faltantes:
        raise KeyError(f"Faltan variables de entorno en {RUTA_ENV}: {', '.join(faltantes)}.")
    return ConfiguracionAzure(
        endpoint=os.environ["FOUNDRY_MODEL_ENDPOINT"],
        deployment_llm=os.environ["FOUNDRY_MODEL_DEPLOYMENT"],
        deployment_embeddings=os.environ["FOUNDRY_EMBEDDING_DEPLOYMENT"],
    )


@dataclass(frozen=True)
class ConfiguracionInsights:
    """Recurso compartido de Application Insights del curso. Son identificadores, no secretos: la conexión
    se autentica con la identidad de Azure (DefaultAzureCredential)."""

    subscription_id: str
    resource_group: str
    app_name: str


def leer_configuracion_insights() -> ConfiguracionInsights:
    """Carga el .env del proyecto y lee las variables INSIGHTS_* del recurso de Application Insights."""
    load_dotenv(RUTA_ENV)
    faltantes = [v for v in VARIABLES_INSIGHTS if not os.environ.get(v)]
    if faltantes:
        raise KeyError(f"Faltan variables de entorno en {RUTA_ENV}: {', '.join(faltantes)}.")
    return ConfiguracionInsights(*(os.environ[v] for v in VARIABLES_INSIGHTS))
