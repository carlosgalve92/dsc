from typing import Final

# Nombre del agente: lo usan el agente y los spans (gen_ai.agent.name) para filtrar sus trazas.
NOMBRE_AGENTE: Final[str] = "BancoCuyDeOroAsesorSdP"

# Identificador fijo del agente (gen_ai.agent.id). Sin él, Agent Framework genera un UUID nuevo en cada
# ejecución del notebook y Application Insights vería un agente distinto por cada kernel.
ID_AGENTE: Final[str] = NOMBRE_AGENTE
