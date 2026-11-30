"""Tool validar_capacidad_pago: límites de endeudamiento, ingreso disponible mínimo (doc_002 › 2) y margen mensual."""

from typing import Annotated, Any

from agent_framework import tool
from pydantic import Field

from dsc.constants.capacidad_pago import AVISO_VALIDACION, DESCRIPCION
from dsc.dominio.politica import INGRESO_DISPONIBLE_MINIMO, LIMITE_ENDEUDAMIENTO
from dsc.tools.registro import registro_invocaciones
from dsc.tools.resultados import resultado_error, resultado_ok
from dsc.utils.common import a_json, es_numero


def _validar(ingreso_neto: object, tipo: object, cuotas_otras_deudas: object,
             cuota_propuesta: object, gastos_fijos: object) -> list[str]:
    errores = []
    if not es_numero(ingreso_neto) or ingreso_neto <= 0:
        errores.append("ingreso_neto debe ser un monto mayor que 0.")
    if tipo not in LIMITE_ENDEUDAMIENTO:
        errores.append("tipo_ingreso debe ser 'dependiente', 'independiente' o 'pensionista'.")
    if not es_numero(cuotas_otras_deudas) or cuotas_otras_deudas < 0:
        errores.append("cuotas_otras_deudas no puede ser negativo (usa 0 si no tiene otras deudas).")
    if not es_numero(cuota_propuesta) or cuota_propuesta <= 0:
        errores.append("cuota_propuesta debe ser un monto mayor que 0.")
    if gastos_fijos is not None and (not es_numero(gastos_fijos) or gastos_fijos < 0):
        errores.append("gastos_fijos no puede ser negativo (omítelo si el cliente no lo indicó).")
    return errores


def evaluar_capacidad_pago(ingreso_neto: object, tipo_ingreso: object, cuotas_otras_deudas: object,
                           cuota_propuesta: object, gastos_fijos: object = None) -> dict[str, Any]:
    """Lógica de validar_capacidad_pago. Nunca lanza excepciones por entradas inválidas.

    `cumple` responde a la política del banco. Si se indican los gastos fijos, `sostenible` responde a otra
    pregunta: si al cliente le alcanza el dinero cada mes (una cuota puede cumplir la política y no ser sostenible).
    """
    tipo = tipo_ingreso.strip().lower() if isinstance(tipo_ingreso, str) else tipo_ingreso
    errores = _validar(ingreso_neto, tipo, cuotas_otras_deudas, cuota_propuesta, gastos_fijos)
    if errores:
        return resultado_error(*errores)

    total_cuotas = cuotas_otras_deudas + cuota_propuesta
    porcentaje = total_cuotas / ingreso_neto
    disponible = ingreso_neto - total_cuotas
    limite = LIMITE_ENDEUDAMIENTO[tipo]

    motivos = []
    if porcentaje > limite:
        motivos.append(f"Las cuotas suman el {porcentaje:.1%} del ingreso y el límite para {tipo} es {limite:.0%}.")
    if disponible < INGRESO_DISPONIBLE_MINIMO:
        motivos.append(f"El ingreso disponible quedaría en S/ {disponible:,.2f}, "
                       f"por debajo del mínimo de S/ {INGRESO_DISPONIBLE_MINIMO:,}.")

    resultado = resultado_ok(
        cumple=not motivos,
        porcentaje_endeudamiento=round(porcentaje * 100, 1),
        limite_porcentaje=round(limite * 100),
        ingreso_disponible=round(disponible, 2),
        ingreso_disponible_minimo=INGRESO_DISPONIBLE_MINIMO,
        motivo=" ".join(motivos) or "La cuota propuesta cumple la política de capacidad de pago.",
    )
    if gastos_fijos is not None:
        margen = disponible - gastos_fijos
        resultado["gastos_fijos"] = gastos_fijos
        resultado["margen_mensual"] = round(margen, 2)
        resultado["sostenible"] = margen >= 0
        resultado["nota_presupuesto"] = (
            f"Después de la cuota, las otras deudas y los gastos fijos le quedan S/ {margen:,.2f} al mes."
            if margen >= 0 else
            f"La cuota no alcanza con el presupuesto indicado: faltarían S/ {-margen:,.2f} al mes."
        )
    resultado["aviso"] = AVISO_VALIDACION
    return resultado


@tool(name="validar_capacidad_pago", description=DESCRIPCION)
def validar_capacidad_pago(
    ingreso_neto: Annotated[float, Field(description="Ingreso neto mensual del cliente en soles.")],
    tipo_ingreso: Annotated[str, Field(description="'dependiente', 'independiente' o 'pensionista'.")],
    cuotas_otras_deudas: Annotated[
        float, Field(description="Suma de cuotas mensuales de otras deudas en soles (0 si no tiene).")],
    cuota_propuesta: Annotated[
        float, Field(description="Cuota mensual propuesta en soles (resultado de simular_cuota).")],
    gastos_fijos: Annotated[
        float | None, Field(description="Gastos fijos mensuales del cliente en soles, si los indicó.")] = None,
) -> str:
    argumentos = {"ingreso_neto": ingreso_neto, "tipo_ingreso": tipo_ingreso,
                  "cuotas_otras_deudas": cuotas_otras_deudas, "cuota_propuesta": cuota_propuesta,
                  "gastos_fijos": gastos_fijos}
    resultado = evaluar_capacidad_pago(**argumentos)
    registro_invocaciones.registrar("validar_capacidad_pago", argumentos, resultado)
    return a_json(resultado)
