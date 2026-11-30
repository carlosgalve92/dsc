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
    "TEA se leen del sistema. Si no tiene código, pasa saldo y tea_porcentaje."
)
MENSAJE_FALTAN_DATOS: Final[str] = (
    "Indica el código del crédito (CEF-0000) o el saldo y la TEA para simular la cuota."
)
