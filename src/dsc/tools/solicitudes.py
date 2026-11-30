"""Tool registrar_solicitud_solucion: registra una solicitud simulada en la base de datos local."""

from typing import Annotated, Any, Final

from agent_framework import FunctionTool, tool
from pydantic import Field

from dsc.constants.solicitudes import (
    AVISO_REGISTRO,
    DESCRIPCION,
    MENSAJE_PAGO_ANTICIPADO,
    MENSAJE_SIN_CONFIRMACION,
    MENSAJE_SOLICITUD_DUPLICADA,
)
from dsc.dominio.politica import (
    CANAL_SOLICITUD_GENERAL,
    CANAL_SOLICITUD_PRESENCIAL,
    DIAS_ADICIONALES_CONSOLIDACION,
    DOCUMENTO_SUSTENTO_GRACIA,
    DOCUMENTOS_BASE,
    DOCUMENTOS_POR_INGRESO,
    SOLUCIONES_SOLO_PRESENCIALES,
    TIEMPOS_RESPUESTA,
    TipoIngreso,
)
from dsc.repositorios import RepositorioCreditos, RepositorioSolicitudes, SolicitudDuplicadaError
from dsc.tools.creditos import obtener_credito
from dsc.tools.elegibilidad import evaluar_elegibilidad_de_credito
from dsc.tools.registro import registro_invocaciones
from dsc.tools.resultados import resultado_error, resultado_ok
from dsc.tools.simulacion import calcular_cuota
from dsc.utils.common import a_json, normalizar_texto

# Clave sin tildes ni mayúsculas → nombre oficial con tildes, tal como aparece en la política.
SOLUCIONES_POR_CLAVE: Final[dict[str, str]] = {normalizar_texto(nombre): nombre for nombre in TIEMPOS_RESPUESTA}


def _documentos_pendientes(tipo_ingreso: TipoIngreso, solucion: str, recibidos: list[str] | None) -> list[str]:
    requeridos = [*DOCUMENTOS_BASE, *DOCUMENTOS_POR_INGRESO[tipo_ingreso]]
    if solucion == "periodo de gracia":
        requeridos.append(DOCUMENTO_SUSTENTO_GRACIA)
    entregados = [normalizar_texto(d) for d in (recibidos or []) if isinstance(d, str) and d.strip()]
    return [doc for doc in requeridos
            if not any(e in normalizar_texto(doc) or normalizar_texto(doc) in e for e in entregados)]


def crear_solicitud(
    id_credito_sintetico: object,
    solucion: object,
    confirmado_por_cliente: object,
    plazo_meses: int | None = None,
    meses_gracia: int = 0,
    documentos_recibidos: list[str] | None = None,
    *,
    repositorio_creditos: RepositorioCreditos,
    repositorio_solicitudes: RepositorioSolicitudes,
) -> dict[str, Any]:
    """Lógica de registrar_solicitud_solucion. Nunca lanza excepciones por entradas inválidas.

    La cuota no la envía el LLM: se recalcula con el saldo y la TEA del crédito, el plazo y los meses de gracia,
    para que lo registrado coincida siempre con simular_cuota.
    """
    if confirmado_por_cliente is not True:
        return resultado_error(MENSAJE_SIN_CONFIRMACION)

    credito, error = obtener_credito(id_credito_sintetico, repositorio=repositorio_creditos)
    if credito is None:
        return resultado_error(error)

    clave = normalizar_texto(solucion) if isinstance(solucion, str) else ""
    if clave == "pago anticipado":
        return resultado_error(MENSAJE_PAGO_ANTICIPADO)
    solucion_norm = SOLUCIONES_POR_CLAVE.get(clave)
    if solucion_norm is None:
        return resultado_error(f"Solución no reconocida: {solucion!r}. Opciones: {sorted(TIEMPOS_RESPUESTA)}.")
    if repositorio_solicitudes.existe_en_evaluacion(credito.id_credito_sintetico):
        return resultado_error(MENSAJE_SOLICITUD_DUPLICADA)

    elegibilidad = evaluar_elegibilidad_de_credito(credito)
    if solucion_norm not in elegibilidad["soluciones_permitidas"]:
        motivo = next((d["motivo"] for d in elegibilidad["soluciones_descartadas"]
                       if d["solucion"] == solucion_norm), "")
        return resultado_error(f"La solución '{solucion_norm}' no está permitida para este crédito. {motivo}".strip())

    cuota = None
    if plazo_meses is not None:
        simulacion = calcular_cuota(credito.saldo_capital, credito.tea_porcentaje, plazo_meses, meses_gracia)
        if not simulacion["ok"]:
            return simulacion
        cuota = simulacion["cuota_mensual"]

    try:
        solicitud = repositorio_solicitudes.registrar(
            id_credito_sintetico=credito.id_credito_sintetico,
            solucion=solucion_norm,
            cuota_mensual_simulada=cuota,
            plazo_meses=plazo_meses,
            documentos_pendientes=_documentos_pendientes(credito.tipo_ingreso, solucion_norm, documentos_recibidos),
        )
    except SolicitudDuplicadaError:          # la base lo impide aunque la verificación anterior fallara
        return resultado_error(MENSAJE_SOLICITUD_DUPLICADA)

    canal = CANAL_SOLICITUD_PRESENCIAL if solucion_norm in SOLUCIONES_SOLO_PRESENCIALES else CANAL_SOLICITUD_GENERAL
    nota_consolidacion = (f"Más hasta {DIAS_ADICIONALES_CONSOLIDACION} días hábiles para pagar a las otras entidades. "
                          if solucion_norm == "consolidación de deudas" else "")
    return resultado_ok(
        numero_solicitud=solicitud.numero_solicitud,
        solucion=solucion_norm,
        cuota_mensual_estimada=solicitud.cuota_mensual_simulada,
        plazo_meses=solicitud.plazo_meses,
        tiempo_respuesta_dias_habiles=TIEMPOS_RESPUESTA[solucion_norm],
        nota_tiempo=nota_consolidacion + "El plazo cuenta desde que la documentación está completa.",
        documentos_pendientes=solicitud.documentos_pendientes,
        canal=canal,
        aviso=AVISO_REGISTRO,
    )


def crear_tool_registro_solicitud(repositorio_creditos: RepositorioCreditos,
                                  repositorio_solicitudes: RepositorioSolicitudes) -> FunctionTool:
    """Crea la Tool conectada a los repositorios de créditos y solicitudes."""

    @tool(name="registrar_solicitud_solucion", description=DESCRIPCION)
    def registrar_solicitud_solucion(
        codigo_credito: Annotated[str, Field(description="Código del crédito, formato CEF-0000.")],
        solucion: Annotated[str, Field(description="Solución elegida, por ejemplo 'reprogramación'.")],
        confirmado_por_cliente: Annotated[
            bool, Field(description="True solo si el cliente confirmó explícitamente la solicitud.")],
        plazo_meses: Annotated[int | None, Field(description="Plazo en meses de la alternativa elegida.")] = None,
        meses_gracia: Annotated[int, Field(description="Meses de periodo de gracia (0 si no aplica).")] = 0,
        documentos_recibidos: Annotated[
            list[str] | None, Field(description="Documentos que el cliente ya tiene listos.")] = None,
    ) -> str:
        argumentos = {"codigo_credito": codigo_credito, "solucion": solucion,
                      "confirmado_por_cliente": confirmado_por_cliente, "plazo_meses": plazo_meses,
                      "meses_gracia": meses_gracia, "documentos_recibidos": documentos_recibidos}
        resultado = crear_solicitud(codigo_credito, solucion, confirmado_por_cliente, plazo_meses, meses_gracia,
                                    documentos_recibidos, repositorio_creditos=repositorio_creditos,
                                    repositorio_solicitudes=repositorio_solicitudes)
        registro_invocaciones.registrar("registrar_solicitud_solucion", argumentos, resultado)
        return a_json(resultado)

    return registrar_solicitud_solucion
