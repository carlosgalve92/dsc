"""Human in the loop: aprobación humana de las Tools con efecto real.

- politica: qué Tools requieren aprobación y cuándo se aprueban automáticamente (config/aprobacion.yaml).
- aprobacion: ejecuta el agente atendiendo las solicitudes de aprobación (una persona o la política decide).

Las Tools solo declaran que requieren aprobación (approval_mode de Agent Framework); esta capa decide, y cada
decisión queda en un span hitl.approval. Este __init__ no importa los submódulos para no crear dependencias
circulares con dsc.tools y dsc.observability.
"""
