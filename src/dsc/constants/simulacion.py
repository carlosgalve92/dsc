from decimal import Decimal
from typing import Final

DOS_DECIMALES: Final[Decimal] = Decimal("0.01")
CUATRO_DECIMALES: Final[Decimal] = Decimal("0.0001")

AVISO_SIMULACION: Final[str] = (
    "Estimación referencial: no incluye seguro de desgravamen, comisiones ni otros cargos; "
    "la cuota final depende de la evaluación crediticia."
)
DESCRIPCION: Final[str] = (
    "Calcula una cuota ESTIMADA (sistema francés) para reprogramación, refinanciamiento, consolidación o periodo "
    "de gracia. Úsala siempre que debas dar una cuota, un plazo o un costo total; nunca calcules cuotas sin esta "
    "herramienta. Si el cliente dio el código de su crédito, pasa codigo_credito y el plazo: el saldo y la "
    "TEA se leen del sistema. Si no tiene código, pasa saldo y tea_porcentaje. Indica siempre la solución que "
    "simulas en solucion: la herramienta comprueba los plazos que permite la política (reprogramación: hasta 24 "
    "meses más que las cuotas pendientes y 72 de plazo total; refinanciamiento: de 12 a 60 meses). Si devuelve "
    "un error de plazo, simula con el plazo máximo que indica; nunca presentes un plazo rechazado."
)
MENSAJE_FALTAN_DATOS: Final[str] = (
    "Indica el código del crédito (CEF-0000) o el saldo y la TEA para simular la cuota."
)
MENSAJE_REPROGRAMACION_SIN_AMPLIAR: Final[str] = (
    "La reprogramación amplía las cuotas pendientes: el plazo debe ser mayor que las {pendientes} cuotas "
    "pendientes del crédito."
)
MENSAJE_REPROGRAMACION_EXCEDE: Final[str] = (
    "Plazo no permitido para la reprogramación: la ampliación máxima es de {ampliacion} meses y el plazo total "
    "no puede superar {plazo_total} meses. Con {pagadas} cuotas pagadas y {pendientes} pendientes, el plazo "
    "máximo es de {maximo} cuotas."
)
MENSAJE_REFINANCIAMIENTO_PLAZO: Final[str] = (
    "Plazo no permitido para el refinanciamiento: debe estar entre {minimo} y {maximo} meses."
)
