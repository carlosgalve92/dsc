"""Monitoreo del agente con OpenTelemetry y Application Insights (Laboratorio 6).

- configuracion: conexión con el Application Insights compartido (configuración de clase).
- spans: patrón común de los spans propios y la función auxiliar de tokens.
- agente: span agent.execution alrededor de cada consulta al agente.
- tools: span tool.<nombre> para cada Tool (FunctionMiddleware).
- inspeccion: copia local de los spans para documentar cada traza en el notebook.

El span rag.retrieval está dentro de dsc.rag.search.recuperar_fragmentos. Este __init__ no importa los
submódulos para no crear dependencias circulares con dsc.rag y dsc.tools.
"""
