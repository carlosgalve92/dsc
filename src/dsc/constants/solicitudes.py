from typing import Final

AVISO_REGISTRO: Final[str] = "La solicitud queda en evaluación: registrarla no significa que esté aprobada."

MENSAJE_SOLICITUD_DUPLICADA: Final[str] = (
    "El crédito ya tiene una solicitud en evaluación; no se puede registrar otra al mismo tiempo."
)
MENSAJE_SIN_CONFIRMACION: Final[str] = (
    "Falta la confirmación explícita del cliente. Pregunta si desea registrar la solicitud."
)
MENSAJE_PAGO_ANTICIPADO: Final[str] = (
    "El pago anticipado no requiere solicitud: se hace directamente en la app móvil, la Banca por Internet "
    "o en agencia."
)

DESCRIPCION: Final[str] = (
    "Registra una solicitud de solución de pago y devuelve el número de solicitud, la cuota estimada, "
    "el tiempo de respuesta y los documentos pendientes. Úsala SOLO cuando el cliente "
    "confirme explícitamente que quiere solicitar una solución concreta; antes de confirmar, no la invoques. "
    "La cuota se vuelve a calcular con el saldo y la TEA del crédito, el plazo y los meses de gracia indicados."
)
