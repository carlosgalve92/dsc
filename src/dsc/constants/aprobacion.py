from typing import Final

# Modo de aprobación de Agent Framework para las Tools que requieren human in the loop.
MODO_REQUIERE_APROBACION: Final[str] = "always_require"

# Rondas máximas de aprobación en una misma consulta (el modelo puede pedir otra Tool tras cada decisión).
MAX_RONDAS_APROBACION: Final[int] = 5

MOTIVO_APROBACION_AUTOMATICA: Final[str] = "Aprobada automáticamente por la política de aprobación."
MOTIVO_APROBADA_POR_PERSONA: Final[str] = "Confirmada por el {aprobador}."
MOTIVO_RECHAZADA_POR_PERSONA: Final[str] = "Cancelada por el {aprobador}."

# Quién confirma si config/aprobacion.yaml no lo indica, y cómo se identifica una decisión de la política.
APROBADOR_POR_DEFECTO: Final[str] = "asesor"
APROBADOR_POLITICA: Final[str] = "politica"
MOTIVO_SIN_APROBADOR: Final[str] = "Rechazada: requiere aprobación humana y no hay un aprobador configurado."
MOTIVO_LIMITE_RONDAS: Final[str] = "Rechazada: se alcanzó el límite de rondas de aprobación."
