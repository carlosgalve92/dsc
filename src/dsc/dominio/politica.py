"""Reglas de la política sintética de soluciones de pago (doc_001, doc_002 y doc_003 del Laboratorio 3).

Todas las cifras y reglas del negocio están en este módulo: si cambia una regla, se cambia solo aquí.
No depende de ningún otro módulo de dsc.
"""

from typing import Final, Literal

TipoSolucion = Literal[
    "reprogramación", "periodo de gracia", "refinanciamiento", "convenio de pago",
    "consolidación de deudas", "pago anticipado", "cambio de fecha de pago",
]
TipoIngreso = Literal["dependiente", "independiente", "pensionista"]

SOLUCIONES: Final[tuple[TipoSolucion, ...]] = (
    "reprogramación", "periodo de gracia", "refinanciamiento", "convenio de pago",
    "consolidación de deudas", "pago anticipado", "cambio de fecha de pago",
)

# --- Elegibilidad (doc_002 › 1, 4 y 5; doc_001) ---
DIAS_MAXIMOS_ATENCION: Final[int] = 120
MIN_CUOTAS_REPROGRAMACION: Final[int] = 6
MAX_CONVENIOS: Final[int] = 2
EDAD_MINIMA: Final[int] = 18
EDAD_MAXIMA_SOLICITUD: Final[int] = 75

# --- Simulación (doc_001) ---
PLAZO_MAXIMO_MESES: Final[int] = 72          # plazo total del crédito (pagadas + nuevas), doc_001 › 1
MAX_AMPLIACION_REPROGRAMACION: Final[int] = 24   # meses que se pueden añadir a las cuotas pendientes, doc_001 › 1
PLAZO_MINIMO_REFINANCIAMIENTO: Final[int] = 12   # doc_001 › 3
PLAZO_MAXIMO_REFINANCIAMIENTO: Final[int] = 60   # doc_001 › 3
MAX_MESES_GRACIA: Final[int] = 3
MAX_PROPORCION_MONTO_ADICIONAL: Final[float] = 0.20

# --- Capacidad de pago (doc_002 › 2) ---
LIMITE_ENDEUDAMIENTO: Final[dict[TipoIngreso, float]] = {
    "dependiente": 0.40, "pensionista": 0.40, "independiente": 0.35,
}
INGRESO_DISPONIBLE_MINIMO: Final[int] = 1300   # S/

# --- Solicitudes (doc_002 › 3; doc_003 › 2 y 3) ---
TIEMPOS_RESPUESTA: Final[dict[TipoSolucion, int]] = {   # días hábiles
    "reprogramación": 2, "cambio de fecha de pago": 2, "periodo de gracia": 3,
    "refinanciamiento": 5, "convenio de pago": 8, "consolidación de deudas": 10,
}
DIAS_ADICIONALES_CONSOLIDACION: Final[int] = 3
SOLUCIONES_SOLO_PRESENCIALES: Final[frozenset[TipoSolucion]] = frozenset(
    {"convenio de pago", "consolidación de deudas"}
)

DOCUMENTOS_BASE: Final[tuple[str, ...]] = ("DNI vigente", "solicitud firmada")
DOCUMENTOS_POR_INGRESO: Final[dict[TipoIngreso, tuple[str, ...]]] = {
    "dependiente": ("3 últimas boletas de pago",),
    "independiente": (
        "recibos por honorarios o estados de cuenta de los últimos 6 meses",
        "última declaración anual del impuesto a la renta (si está obligado)",
    ),
    "pensionista": ("2 últimas boletas de pensión",),
}
DOCUMENTO_SUSTENTO_GRACIA: Final[str] = "sustento de la disminución temporal de ingresos"

# --- Canales (los mismos de la sección canales del system prompt) ---
CANAL_ASESOR_HUMANO: Final[str] = "la Banca por Teléfono al (01) 000-9999 o en una agencia"
CANAL_SOLICITUD_PRESENCIAL: Final[str] = (
    "Debe completarse con firma en agencia o por la Banca por Teléfono al (01) 000-9999."
)
CANAL_SOLICITUD_GENERAL: Final[str] = (
    "Puede continuar por la app móvil, en agencia o por la Banca por Teléfono al (01) 000-9999."
)


def soluciones_por_atraso(dias_atraso: int) -> tuple[TipoSolucion, ...]:
    """Segmentación por días de atraso (doc_002 › 1)."""
    if dias_atraso == 0:
        return ("reprogramación", "refinanciamiento", "consolidación de deudas",
                "pago anticipado", "cambio de fecha de pago")
    if dias_atraso <= 30:
        return ("reprogramación", "refinanciamiento", "periodo de gracia")
    if dias_atraso <= 60:
        return ("refinanciamiento", "convenio de pago")
    if dias_atraso <= DIAS_MAXIMOS_ATENCION:
        return ("convenio de pago",)
    return ()
