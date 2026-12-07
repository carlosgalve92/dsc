"""Conexión con el Application Insights compartido del curso (configuración vista en clase).

Se ejecuta una sola vez por kernel, antes de crear el cliente y el agente. La autenticación usa la
identidad de Azure (DefaultAzureCredential): no hay API keys ni connection strings en el código o el .env.
"""

import os
import warnings
from collections.abc import Sequence
from typing import Any

from dsc.config import ConfiguracionInsights, leer_configuracion_insights
from dsc.constants.telemetria import VARIABLES_OTEL

_estado: dict[str, bool] = {"configurada": False}


def telemetria_configurada() -> bool:
    return _estado["configurada"]


def configurar_telemetria(credential: Any, configuracion: ConfiguracionInsights | None = None, *,
                          span_processors: Sequence[Any] = ()) -> None:
    """Configura OpenTelemetry con exportación a Application Insights e instrumentación de Agent Framework.

    span_processors: procesadores adicionales; por ejemplo, el de `SpansEnMemoria`, que guarda una copia
    local de los spans para documentar las pruebas en el notebook.

    OpenTelemetry solo admite una configuración por proceso: si ya se configuró, no se repite (para
    cambiarla, reiniciar el kernel y ejecutar las celdas en orden).
    """
    if _estado["configurada"]:
        warnings.warn("OpenTelemetry ya está configurado en este kernel: no se repite la inicialización. "
                      "Para cambiarla, reinicia el kernel y ejecuta las celdas en orden.", stacklevel=2)
        return

    # Importaciones aquí: importar dsc no carga el exportador de Azure Monitor.
    from azure.mgmt.applicationinsights import ApplicationInsightsManagementClient
    from microsoft.opentelemetry import use_microsoft_opentelemetry

    configuracion = configuracion or leer_configuracion_insights()
    os.environ.update(VARIABLES_OTEL)

    cliente = ApplicationInsightsManagementClient(credential=credential,
                                                  subscription_id=configuracion.subscription_id)
    componente = cliente.components.get(resource_group_name=configuracion.resource_group,
                                        resource_name=configuracion.app_name)

    # No combinar con configure_azure_monitor() en el mismo proceso.
    use_microsoft_opentelemetry(
        enable_azure_monitor=True,
        azure_monitor_connection_string=componente.connection_string,
        azure_monitor_exporter_credential=credential,
        enable_console=False,
        instrumentation_options={"agent_framework": {"enabled": True}},
        span_processors=list(span_processors),
    )
    _estado["configurada"] = True


def enviar_trazas_pendientes(timeout_ms: int = 30_000) -> bool:
    """Envía a Application Insights los spans que el exportador aún tiene en cola (se envían por lotes)."""
    from opentelemetry import trace

    proveedor = trace.get_tracer_provider()
    force_flush = getattr(proveedor, "force_flush", None)
    return bool(force_flush(timeout_ms)) if force_flush else False
