from typing import Final

MENSAJE_CODIGO_FALTANTE: Final[str] = "Indica el código del crédito, por ejemplo CEF-0001."
MENSAJE_FORMATO_INVALIDO: Final[str] = "Formato inválido: '{valor}'. El código debe tener el formato CEF-0000."
MENSAJE_NO_ENCONTRADO: Final[str] = (
    "No existe el crédito {codigo} en el sistema. No supongas ningún dato: indica que el código no existe y "
    "que debe verificarse con el cliente."
)

DESCRIPCION: Final[str] = (
    "Consulta el estado de un crédito efectivo personal del cliente: saldo, "
    "cuota, TEA, cuotas pagadas y pendientes, días de atraso, convenios, proceso judicial, edad del titular y "
    "tipo de ingreso. Úsala cuando el cliente indique el código de su crédito (formato CEF-0000), antes de "
    "recomendar soluciones o simular cuotas."
)
