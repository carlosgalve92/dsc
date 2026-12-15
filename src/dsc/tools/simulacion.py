"""Tool simular_cuota: cuota estimada con sistema francés y TEA convertida a tasa efectiva mensual (TEM)."""

from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated, Any

from agent_framework import FunctionTool, tool
from pydantic import Field

from dsc.constants.simulacion import (
    AVISO_SIMULACION,
    CUATRO_DECIMALES,
    DESCRIPCION,
    DOS_DECIMALES,
    MENSAJE_FALTAN_DATOS,
    MENSAJE_REFINANCIAMIENTO_PLAZO,
    MENSAJE_REPROGRAMACION_EXCEDE,
    MENSAJE_REPROGRAMACION_SIN_AMPLIAR,
)
from dsc.dominio.modelos import Credito
from dsc.dominio.politica import (
    MAX_AMPLIACION_REPROGRAMACION,
    MAX_MESES_GRACIA,
    MAX_PROPORCION_MONTO_ADICIONAL,
    PLAZO_MAXIMO_MESES,
    PLAZO_MAXIMO_REFINANCIAMIENTO,
    PLAZO_MINIMO_REFINANCIAMIENTO,
)
from dsc.repositorios.creditos import RepositorioCreditos
from dsc.tools.creditos import obtener_credito
from dsc.tools.resultados import resultado_error, resultado_ok
from dsc.utils.common import a_json, es_entero, es_numero, normalizar_texto


def _validar(saldo: object, tea_porcentaje: object, plazo_meses: object,
             meses_gracia: object, monto_adicional: object) -> list[str]:
    errores = []
    if not es_numero(saldo) or saldo <= 0:
        errores.append("saldo debe ser un monto mayor que 0.")
    if not es_numero(tea_porcentaje) or not 0 <= tea_porcentaje <= 100:
        errores.append("tea_porcentaje debe estar entre 0 y 100 (por ejemplo, 31.5 para 31.5 %).")
    if not es_entero(plazo_meses) or not 1 <= plazo_meses <= PLAZO_MAXIMO_MESES:
        errores.append(f"plazo_meses debe ser un entero entre 1 y {PLAZO_MAXIMO_MESES} "
                       "(plazo total máximo de la política).")
    if not es_entero(meses_gracia) or not 0 <= meses_gracia <= MAX_MESES_GRACIA:
        errores.append(f"meses_gracia debe ser un entero entre 0 y {MAX_MESES_GRACIA} (periodo de gracia máximo).")
    if not es_numero(monto_adicional) or monto_adicional < 0:
        errores.append("monto_adicional no puede ser negativo.")
    if errores:
        return errores
    if meses_gracia >= plazo_meses:
        return ["meses_gracia debe ser menor que plazo_meses."]
    if monto_adicional > MAX_PROPORCION_MONTO_ADICIONAL * saldo:
        return ["El monto adicional del refinanciamiento no puede superar el 20 % del saldo a refinanciar."]
    return []


def plazo_maximo_reprogramacion(cuotas_pagadas: int, cuotas_pendientes: int) -> int:
    """Cuotas nuevas máximas de una reprogramación (doc_001 › 1): ampliación de 24 meses y plazo total de 72."""
    return min(cuotas_pendientes + MAX_AMPLIACION_REPROGRAMACION, PLAZO_MAXIMO_MESES - cuotas_pagadas)


def validar_plazo_solucion(solucion: object, plazo_meses: object, credito: Credito | None) -> str | None:
    """Comprueba el plazo según la solución. Devuelve el mensaje de error o None si el plazo es válido.

    Solo valida la reprogramación (necesita las cuotas del crédito) y el refinanciamiento; para las demás
    soluciones, o si no se indica, vale el plazo total máximo de la política que ya comprueba _validar.
    """
    if not isinstance(solucion, str) or not es_entero(plazo_meses):
        return None
    tipo = normalizar_texto(solucion)
    if tipo == "reprogramacion" and credito is not None:
        if plazo_meses <= credito.cuotas_pendientes:
            return MENSAJE_REPROGRAMACION_SIN_AMPLIAR.format(pendientes=credito.cuotas_pendientes)
        maximo = plazo_maximo_reprogramacion(credito.cuotas_pagadas, credito.cuotas_pendientes)
        if plazo_meses > maximo:
            return MENSAJE_REPROGRAMACION_EXCEDE.format(
                ampliacion=MAX_AMPLIACION_REPROGRAMACION, plazo_total=PLAZO_MAXIMO_MESES,
                pagadas=credito.cuotas_pagadas, pendientes=credito.cuotas_pendientes, maximo=maximo)
    if tipo == "refinanciamiento" and not (
            PLAZO_MINIMO_REFINANCIAMIENTO <= plazo_meses <= PLAZO_MAXIMO_REFINANCIAMIENTO):
        return MENSAJE_REFINANCIAMIENTO_PLAZO.format(minimo=PLAZO_MINIMO_REFINANCIAMIENTO,
                                                     maximo=PLAZO_MAXIMO_REFINANCIAMIENTO)
    return None


def _redondear(valor: Decimal) -> float:
    return float(valor.quantize(DOS_DECIMALES, ROUND_HALF_UP))


def calcular_cuota(saldo: object, tea_porcentaje: object, plazo_meses: object,
                   meses_gracia: object = 0, monto_adicional: object = 0) -> dict[str, Any]:
    """Cuota con saldo y TEA explícitos. Nunca lanza excepciones por entradas inválidas."""
    errores = _validar(saldo, tea_porcentaje, plazo_meses, meses_gracia, monto_adicional)
    if errores:
        return resultado_error(*errores)

    capital = Decimal(str(saldo)) + Decimal(str(monto_adicional))
    tem = Decimal(str((1 + tea_porcentaje / 100) ** (1 / 12) - 1))   # TEM = (1 + TEA)^(1/12) − 1
    meses_amortizacion = plazo_meses - meses_gracia

    cuota = capital / meses_amortizacion if tem == 0 else capital * tem / (1 - (1 + tem) ** (-meses_amortizacion))
    cuota_gracia = capital * tem                        # durante la gracia solo se pagan intereses
    total_pagado = cuota * meses_amortizacion + cuota_gracia * meses_gracia

    return resultado_ok(
        capital_financiado=_redondear(capital),
        tea_porcentaje=tea_porcentaje,
        tem_porcentaje=float((tem * 100).quantize(CUATRO_DECIMALES)),
        plazo_total_meses=plazo_meses,
        meses_gracia=meses_gracia,
        cuota_durante_gracia=_redondear(cuota_gracia) if meses_gracia else None,
        cuota_mensual=_redondear(cuota),
        total_intereses=_redondear(total_pagado - capital),
        total_a_pagar=_redondear(total_pagado),
        moneda="PEN",
        aviso=AVISO_SIMULACION,
    )


def simular(
    plazo_meses: object,
    id_credito_sintetico: object = None,
    saldo: object = None,
    tea_porcentaje: object = None,
    meses_gracia: object = 0,
    monto_adicional: object = 0,
    solucion: object = None,
    *,
    repositorio: RepositorioCreditos,
) -> dict[str, Any]:
    """Lógica de simular_cuota: con código de crédito, el saldo y la TEA se leen de la base.

    Si se indica la solución, se comprueba además el plazo que permite la política para ella.
    """
    if id_credito_sintetico is not None:
        credito, error = obtener_credito(id_credito_sintetico, repositorio=repositorio)
        if credito is None:
            return resultado_error(error)
        if (error_plazo := validar_plazo_solucion(solucion, plazo_meses, credito)) is not None:
            return resultado_error(error_plazo)
        resultado = calcular_cuota(credito.saldo_capital, credito.tea_porcentaje, plazo_meses,
                                   meses_gracia, monto_adicional)
        return {**resultado, "codigo_credito": credito.id_credito_sintetico} if resultado["ok"] else resultado

    if saldo is None or tea_porcentaje is None:
        return resultado_error(MENSAJE_FALTAN_DATOS)
    if (error_plazo := validar_plazo_solucion(solucion, plazo_meses, None)) is not None:
        return resultado_error(error_plazo)
    return calcular_cuota(saldo, tea_porcentaje, plazo_meses, meses_gracia, monto_adicional)


def crear_tool_simulacion(repositorio: RepositorioCreditos) -> FunctionTool:
    """Crea la Tool conectada a un repositorio de créditos."""

    @tool(name="simular_cuota", description=DESCRIPCION)
    def simular_cuota(
        plazo_meses: Annotated[int, Field(description=f"Plazo total en meses (1 a {PLAZO_MAXIMO_MESES}).")],
        codigo_credito: Annotated[
            str | None, Field(description="Código del crédito (CEF-0000): toma su saldo y su TEA.")] = None,
        saldo: Annotated[float | None, Field(description="Solo sin código: saldo a financiar en soles.")] = None,
        tea_porcentaje: Annotated[
            float | None, Field(description="Solo sin código: TEA en porcentaje, p. ej. 31.5.")] = None,
        meses_gracia: Annotated[int, Field(description=f"Meses de periodo de gracia (0 a {MAX_MESES_GRACIA}).")] = 0,
        monto_adicional: Annotated[
            float, Field(description="Monto adicional de refinanciamiento en soles (máx. 20 % del saldo).")] = 0,
        solucion: Annotated[
            str | None, Field(description="Solución que se simula, p. ej. reprogramación o refinanciamiento: "
                                          "comprueba su plazo permitido.")] = None,
    ) -> str:
        resultado = simular(plazo_meses, codigo_credito, saldo, tea_porcentaje, meses_gracia, monto_adicional,
                            solucion, repositorio=repositorio)
        return a_json(resultado)

    return simular_cuota
