from typing import Final

DESCRIPCION: Final[str] = (
    "Aplica las reglas de la política del banco para indicar qué soluciones de pago están permitidas y cuáles "
    "se descartan (con su motivo), según días de atraso, cuotas pagadas, convenios, edad, proceso judicial y "
    "solicitudes en evaluación. Úsala antes de presentar alternativas. Si el cliente dio el código de su "
    "crédito, pasa SOLO codigo_credito: los datos se leen del sistema. Si no tiene código, pasa los datos "
    "que indicó el cliente (dias_atraso, cuotas_pagadas, num_convenios y edad son obligatorios en ese caso)."
)
MENSAJE_FALTAN_DATOS: Final[str] = (
    "Indica el código del crédito (CEF-0000) o, si el cliente no lo tiene, dias_atraso, cuotas_pagadas, "
    "num_convenios y edad."
)
