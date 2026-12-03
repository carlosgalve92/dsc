from typing import Final

AVISO_VALIDACION: Final[str] = (
    "Validación referencial: la aprobación final depende de la evaluación crediticia."
)
# Lo que indica la política (doc_002 › 2) cuando la cuota no cumple: el agente lo recibe de la Tool y lo transmite.
RECOMENDACION_NO_CUMPLE: Final[str] = (
    "Según la política, se debe evaluar un plazo mayor u otra solución: no se puede aprobar una cuota que no "
    "cumpla la capacidad de pago."
)
DESCRIPCION: Final[str] = (
    "Verifica si una cuota propuesta cumple la política de capacidad de pago del banco: máximo 40 % del ingreso "
    "neto (dependientes y pensionistas) o 35 % (independientes) y un ingreso disponible mínimo de S/ 1,300. "
    "Si el cliente indicó sus gastos fijos, pásalos en gastos_fijos: la herramienta calcula el margen mensual "
    "que le queda y si la cuota es sostenible para su presupuesto. Úsala después de simular_cuota y antes de "
    "recomendar una alternativa; no hagas estas restas por tu cuenta."
)
