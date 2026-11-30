"""Tool identificar_soluciones_elegibles: reglas deterministas de la política sintética (doc_002)."""

from typing import Annotated, Any

from agent_framework import FunctionTool, tool
from pydantic import Field

from dsc.constants.elegibilidad import DESCRIPCION, MENSAJE_FALTAN_DATOS
from dsc.dominio.modelos import Credito
from dsc.dominio.politica import (
    CANAL_ASESOR_HUMANO,
    DIAS_MAXIMOS_ATENCION,
    EDAD_MAXIMA_SOLICITUD,
    EDAD_MINIMA,
    MAX_CONVENIOS,
    MIN_CUOTAS_REPROGRAMACION,
    SOLUCIONES,
    TipoSolucion,
    soluciones_por_atraso,
)
from dsc.repositorios.creditos import RepositorioCreditos
from dsc.tools.creditos import obtener_credito
from dsc.tools.registro import registro_invocaciones
from dsc.tools.resultados import resultado_error, resultado_ok
from dsc.utils.common import a_json, es_entero


def _motivo_restriccion_general(
    *, dias_atraso: int, edad: int, proceso_judicial: bool, solicitud_en_evaluacion: bool,
) -> str | None:
    """Restricciones que descartan todas las soluciones (doc_002 › 4 y › 5)."""
    if proceso_judicial:
        return "El crédito tiene un proceso judicial iniciado."
    if solicitud_en_evaluacion:
        return "Ya existe otra solicitud de solución de pago en evaluación."
    if not EDAD_MINIMA <= edad <= EDAD_MAXIMA_SOLICITUD:
        return f"La edad del titular debe estar entre {EDAD_MINIMA} y {EDAD_MAXIMA_SOLICITUD} años al solicitar."
    if dias_atraso > DIAS_MAXIMOS_ATENCION:
        return f"Más de {DIAS_MAXIMOS_ATENCION} días de atraso: el caso pasa al área de recuperaciones."
    return None


def _motivo_descarte(
    solucion: TipoSolucion, *, dias_atraso: int, cuotas_pagadas: int, num_convenios: int,
    periodo_gracia_ultimos_24_meses: bool, cambio_fecha_ultimos_12_meses: bool,
) -> str | None:
    """Motivo por el que una solución concreta no aplica, o None si está permitida."""
    if solucion not in soluciones_por_atraso(dias_atraso):
        return f"No aplica con {dias_atraso} días de atraso (segmentación por días de atraso)."
    if solucion == "reprogramación" and cuotas_pagadas < MIN_CUOTAS_REPROGRAMACION:
        return f"Requiere al menos {MIN_CUOTAS_REPROGRAMACION} cuotas pagadas (tiene {cuotas_pagadas})."
    if solucion == "periodo de gracia" and periodo_gracia_ultimos_24_meses:
        return "Solo se otorga un periodo de gracia cada 24 meses por crédito."
    if solucion == "convenio de pago" and num_convenios >= MAX_CONVENIOS:
        return f"Ya alcanzó el máximo de {MAX_CONVENIOS} convenios de pago."
    if solucion == "cambio de fecha de pago" and cambio_fecha_ultimos_12_meses:
        return "El cambio de fecha solo se permite una vez cada 12 meses."
    return None


def evaluar_elegibilidad(
    dias_atraso: object,
    cuotas_pagadas: object,
    num_convenios: object,
    edad: object,
    proceso_judicial: bool = False,
    solicitud_en_evaluacion: bool = False,
    periodo_gracia_ultimos_24_meses: bool = False,
    cambio_fecha_ultimos_12_meses: bool = False,
    solucion_vigente: str | None = None,
) -> dict[str, Any]:
    """Reglas de elegibilidad a partir de datos sueltos. Nunca lanza excepciones por entradas inválidas."""
    enteros = {"dias_atraso": dias_atraso, "cuotas_pagadas": cuotas_pagadas,
               "num_convenios": num_convenios, "edad": edad}
    errores = [f"{nombre} debe ser un número entero mayor o igual a 0 (recibido: {valor!r})."
               for nombre, valor in enteros.items() if not es_entero(valor) or valor < 0]
    if errores:
        return resultado_error(*errores)

    motivo_general = _motivo_restriccion_general(
        dias_atraso=dias_atraso, edad=edad,
        proceso_judicial=proceso_judicial, solicitud_en_evaluacion=solicitud_en_evaluacion,
    )
    permitidas: list[TipoSolucion] = []
    descartadas: list[dict[str, str]] = []

    for solucion in SOLUCIONES:
        if motivo_general:
            motivo = motivo_general
        elif solucion_vigente and solucion != "pago anticipado":
            motivo = f"Ya tiene una solución vigente ({solucion_vigente}); solo se permite además el pago anticipado."
        else:
            motivo = _motivo_descarte(
                solucion, dias_atraso=dias_atraso, cuotas_pagadas=cuotas_pagadas, num_convenios=num_convenios,
                periodo_gracia_ultimos_24_meses=periodo_gracia_ultimos_24_meses,
                cambio_fecha_ultimos_12_meses=cambio_fecha_ultimos_12_meses,
            )
        if motivo:
            descartadas.append({"solucion": solucion, "motivo": motivo})
        else:
            permitidas.append(solucion)

    resultado = resultado_ok(soluciones_permitidas=permitidas, soluciones_descartadas=descartadas)
    if not permitidas:
        resultado["derivacion"] = (
            f"No hay soluciones disponibles desde este canal: derivar a un asesor humano por {CANAL_ASESOR_HUMANO}."
        )
    return resultado


def evaluar_elegibilidad_de_credito(credito: Credito) -> dict[str, Any]:
    """Aplica evaluar_elegibilidad a un crédito de la base."""
    return evaluar_elegibilidad(
        dias_atraso=credito.dias_atraso, cuotas_pagadas=credito.cuotas_pagadas,
        num_convenios=credito.num_convenios, edad=credito.edad_titular,
        proceso_judicial=credito.proceso_judicial, solicitud_en_evaluacion=credito.solicitud_en_evaluacion,
        periodo_gracia_ultimos_24_meses=credito.periodo_gracia_ultimos_24_meses,
        cambio_fecha_ultimos_12_meses=credito.cambio_fecha_ultimos_12_meses,
        solucion_vigente=credito.solucion_vigente,
    )


def identificar_elegibilidad(
    id_credito_sintetico: object = None,
    dias_atraso: object = None,
    cuotas_pagadas: object = None,
    num_convenios: object = None,
    edad: object = None,
    proceso_judicial: bool = False,
    solicitud_en_evaluacion: bool = False,
    periodo_gracia_ultimos_24_meses: bool = False,
    cambio_fecha_ultimos_12_meses: bool = False,
    solucion_vigente: str | None = None,
    *,
    repositorio: RepositorioCreditos,
) -> dict[str, Any]:
    """Lógica de identificar_soluciones_elegibles.

    Con código de crédito, los datos se leen de la base (el LLM no los copia). Sin código, se usan los datos
    que indicó el cliente.
    """
    if id_credito_sintetico is not None:
        credito, error = obtener_credito(id_credito_sintetico, repositorio=repositorio)
        if credito is None:
            return resultado_error(error)
        return {**evaluar_elegibilidad_de_credito(credito), "codigo_credito": credito.id_credito_sintetico}

    if any(valor is None for valor in (dias_atraso, cuotas_pagadas, num_convenios, edad)):
        return resultado_error(MENSAJE_FALTAN_DATOS)
    return evaluar_elegibilidad(
        dias_atraso, cuotas_pagadas, num_convenios, edad,
        proceso_judicial=proceso_judicial, solicitud_en_evaluacion=solicitud_en_evaluacion,
        periodo_gracia_ultimos_24_meses=periodo_gracia_ultimos_24_meses,
        cambio_fecha_ultimos_12_meses=cambio_fecha_ultimos_12_meses, solucion_vigente=solucion_vigente,
    )


def crear_tool_elegibilidad(repositorio: RepositorioCreditos) -> FunctionTool:
    """Crea la Tool conectada a un repositorio de créditos."""

    @tool(name="identificar_soluciones_elegibles", description=DESCRIPCION)
    def identificar_soluciones_elegibles(
        codigo_credito: Annotated[
            str | None, Field(description="Código del crédito (CEF-0000). Si el cliente lo dio, basta con este dato.")
        ] = None,
        dias_atraso: Annotated[
            int | None, Field(description="Solo sin código: días de atraso (0 si está al día).")] = None,
        cuotas_pagadas: Annotated[
            int | None, Field(description="Solo sin código: cuotas ya pagadas.")] = None,
        num_convenios: Annotated[
            int | None, Field(description="Solo sin código: convenios de pago que ya tuvo.")] = None,
        edad: Annotated[
            int | None, Field(description="Solo sin código: edad del titular en años.")] = None,
        proceso_judicial: Annotated[bool, Field(description="Solo sin código: True si hay proceso judicial.")] = False,
        solicitud_en_evaluacion: Annotated[
            bool, Field(description="Solo sin código: True si ya hay otra solicitud en evaluación.")] = False,
        periodo_gracia_ultimos_24_meses: Annotated[
            bool, Field(description="Solo sin código: True si tuvo periodo de gracia en 24 meses.")] = False,
        cambio_fecha_ultimos_12_meses: Annotated[
            bool, Field(description="Solo sin código: True si cambió la fecha de pago en 12 meses.")] = False,
        solucion_vigente: Annotated[
            str | None, Field(description="Solo sin código: solución de pago vigente, si existe.")] = None,
    ) -> str:
        argumentos = {
            "codigo_credito": codigo_credito, "dias_atraso": dias_atraso,
            "cuotas_pagadas": cuotas_pagadas, "num_convenios": num_convenios, "edad": edad,
            "proceso_judicial": proceso_judicial, "solicitud_en_evaluacion": solicitud_en_evaluacion,
            "periodo_gracia_ultimos_24_meses": periodo_gracia_ultimos_24_meses,
            "cambio_fecha_ultimos_12_meses": cambio_fecha_ultimos_12_meses, "solucion_vigente": solucion_vigente,
        }
        datos = {clave: valor for clave, valor in argumentos.items() if clave != "codigo_credito"}
        resultado = identificar_elegibilidad(codigo_credito, **datos, repositorio=repositorio)
        registro_invocaciones.registrar("identificar_soluciones_elegibles", argumentos, resultado)
        return a_json(resultado)

    return identificar_soluciones_elegibles
