"""Tool consultar_credito_cliente: consulta un crédito ficticio en la base SQLite local."""

from typing import Annotated, Any

from agent_framework import FunctionTool, tool
from pydantic import Field, ValidationError

from dsc.constants.creditos import (
    DESCRIPCION,
    MENSAJE_CODIGO_FALTANTE,
    MENSAJE_FORMATO_INVALIDO,
    MENSAJE_NO_ENCONTRADO,
)
from dsc.dominio.modelos import ConsultaCredito, Credito
from dsc.repositorios.creditos import RepositorioCreditos
from dsc.tools.registro import registro_invocaciones
from dsc.tools.resultados import resultado_error, resultado_ok
from dsc.utils.common import a_json

DescripcionCodigo = Annotated[str, Field(description="Código del crédito del cliente, formato CEF-0000.")]


def _mensaje_validacion(error: ValidationError, valor: object) -> str:
    """Traduce el error de Pydantic a un mensaje que el agente pueda explicar al cliente."""
    if error.errors()[0]["type"] == "string_pattern_mismatch":
        return MENSAJE_FORMATO_INVALIDO.format(valor=valor)
    return MENSAJE_CODIGO_FALTANTE            # string_type (None, números) o string_too_short (texto vacío)


def obtener_credito(id_credito_sintetico: object, *,
                    repositorio: RepositorioCreditos) -> tuple[Credito | None, str | None]:
    """Valida el código y busca el crédito. Devuelve (crédito, None) o (None, mensaje de error).

    La usan todas las Tools que reciben un código de crédito, para validar igual en todas.
    """
    try:
        consulta = ConsultaCredito(id_credito_sintetico=id_credito_sintetico)
    except ValidationError as error:
        return None, _mensaje_validacion(error, id_credito_sintetico)
    credito = repositorio.obtener(consulta.id_credito_sintetico)
    if credito is None:
        return None, MENSAJE_NO_ENCONTRADO.format(codigo=consulta.id_credito_sintetico)
    return credito, None


def credito_para_agente(credito: Credito) -> dict[str, Any]:
    """Datos del crédito tal como los ve el agente: sin la descripción del caso de prueba y con la clave
    `codigo_credito` (el nombre interno id_credito_sintetico no se expone)."""
    datos = credito.model_dump(exclude={"descripcion_caso"})
    return {"codigo_credito": datos.pop("id_credito_sintetico"), **datos}


def buscar_credito(id_credito_sintetico: object, *, repositorio: RepositorioCreditos) -> dict[str, Any]:
    """Lógica de consultar_credito_cliente. Nunca lanza excepciones por entradas inválidas."""
    credito, error = obtener_credito(id_credito_sintetico, repositorio=repositorio)
    if credito is None:
        return resultado_error(error)
    return resultado_ok(credito=credito_para_agente(credito))


def crear_tool_consulta_credito(repositorio: RepositorioCreditos) -> FunctionTool:
    """Crea la Tool conectada a un repositorio de créditos."""

    @tool(name="consultar_credito_cliente", description=DESCRIPCION)
    def consultar_credito_cliente(codigo_credito: DescripcionCodigo) -> str:
        argumentos = {"codigo_credito": codigo_credito}
        resultado = buscar_credito(codigo_credito, repositorio=repositorio)
        registro_invocaciones.registrar("consultar_credito_cliente", argumentos, resultado)
        return a_json(resultado)

    return consultar_credito_cliente
