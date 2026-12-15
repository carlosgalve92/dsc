"""Recursos de la app: los mismos pasos que la celda de configuración del notebook del Laboratorio 6.

Autenticación con DefaultAzureCredential (Microsoft Entra ID): no hay API keys en el código ni en el .env.
"""

import json
from dataclasses import dataclass, field, replace
from typing import Any

from agent_framework import Agent
from azure.identity import DefaultAzureCredential

from dsc.agents.sdp_cef import get_sdp_cef_agent
from dsc.clientes import crear_cliente_chat, crear_cliente_embeddings
from dsc.config import cargar_config, leer_configuracion_azure
from dsc.constants.common import PROJECT_ROOT
from dsc.constants.repositorios import RUTA_DB
from dsc.hitl.politica import PoliticaAprobacion
from dsc.rag.create import abrir_coleccion
from dsc.rag.indexar import indexar_documentos
from dsc.repositorios import BaseDatosDemo, RepositorioCreditos, RepositorioSolicitudes
from dsc.strategies.compaction import (
    CompactacionConRegistro,
    crear_estrategia_compactacion,
)
from dsc.tools import crear_tools
from dsc.tools.registro import RegistroInvocaciones


@dataclass
class RecursosApp:
    agente: Agent
    politica: PoliticaAprobacion
    repositorio_solicitudes: RepositorioSolicitudes
    registro: RegistroInvocaciones               # Tools ejecutadas: alimenta "Información utilizada"
    modelo: str
    trazas: str                                  # estado de la telemetría, para mostrarlo en la barra lateral
    documentos: list[dict] = field(default_factory=list)   # título y archivo de cada documento: verifica citas


def politica_de_la_app() -> PoliticaAprobacion:
    """La app existe para la aprobación humana: la activa siempre. El YAML sigue decidiendo qué Tools la
    requieren y la regla automática."""
    return replace(PoliticaAprobacion.desde_config(), activa=True)


def configurar_trazas(credential: Any) -> str:
    """Conecta con Application Insights como en el notebook. Si falla, la app funciona sin exportar trazas."""
    from dsc.observability.configuracion import (
        configurar_telemetria,
        telemetria_configurada,
    )

    if telemetria_configurada():
        return "Application Insights"
    try:
        configurar_telemetria(credential)
    except Exception as exc:                     # la app sigue: solo se pierde la exportación de trazas
        return f"desactivadas ({type(exc).__name__}: {exc})"
    return "Application Insights"


async def crear_recursos() -> RecursosApp:
    credential = DefaultAzureCredential()
    trazas = configurar_trazas(credential)       # antes de crear el cliente y el agente, como en el notebook

    configuracion_azure = leer_configuracion_azure()
    client = crear_cliente_chat(configuracion_azure, credential)
    cliente_embeddings = crear_cliente_embeddings(configuracion_azure, credential)

    base_demo = BaseDatosDemo(RUTA_DB)
    base_demo.recrear()                          # cada inicio de la app parte sin solicitudes
    repositorio_creditos = RepositorioCreditos(base_demo)
    repositorio_solicitudes = RepositorioSolicitudes(base_demo)
    repositorio_creditos.cargar_desde_json(PROJECT_ROOT / "data/in/lab_04/creditos_demo.json")

    with open(PROJECT_ROOT / "data/in/lab_03/documentos_sinteticos.json", encoding="utf-8") as f:
        documentos = json.load(f)
    coleccion = abrir_coleccion(cargar_config("rag"))
    if coleccion.count() == 0:
        await indexar_documentos(documentos, coleccion, cliente_embeddings)

    politica = politica_de_la_app()
    tools = crear_tools(coleccion=coleccion, cliente_embeddings=cliente_embeddings,
                        repositorio_creditos=repositorio_creditos, repositorio_solicitudes=repositorio_solicitudes,
                        politica_aprobacion=politica)
    compactacion = CompactacionConRegistro(crear_estrategia_compactacion(client, cargar_config("compaction")),
                                           mostrar=False)
    registro = RegistroInvocaciones(mostrar=False)
    agente = get_sdp_cef_agent(client=client, tools=tools, compaction_strategy=compactacion, registro=registro)
    return RecursosApp(agente=agente, politica=politica, repositorio_solicitudes=repositorio_solicitudes,
                       registro=registro, modelo=configuracion_azure.deployment_llm, trazas=trazas,
                       documentos=[{"titulo": d["titulo"], "fuente": d["fuente"]} for d in documentos])
