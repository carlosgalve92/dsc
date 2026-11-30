"""Modelos Pydantic de los datos ficticios del Laboratorio 4."""

from typing import Annotated, Final, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from dsc.dominio.politica import EDAD_MINIMA, TipoIngreso

PATRON_CODIGO_CREDITO: Final[str] = r"^CEF-\d{4}$"
CodigoCredito = Annotated[str, StringConstraints(min_length=1, pattern=PATRON_CODIGO_CREDITO)]


class ConsultaCredito(BaseModel):
    """Entrada de la Tool consultar_credito_cliente."""

    model_config = ConfigDict(strict=True, frozen=True)   # sin conversión de tipos e inmutable

    id_credito_sintetico: CodigoCredito

    @field_validator("id_credito_sintetico", mode="before")
    @classmethod
    def normalizar_codigo(cls, valor: object) -> object:
        """Quita espacios y pasa a mayúsculas antes de validar el patrón (" cef-0002 " → "CEF-0002")."""
        return valor.strip().upper() if isinstance(valor, str) else valor


class Credito(BaseModel):
    """Crédito ficticio: registro de creditos_demo.json y fila de la tabla creditos."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id_credito_sintetico: CodigoCredito
    descripcion_caso: str
    producto: str
    moneda: Literal["PEN"]
    saldo_capital: float = Field(gt=0)
    tea_porcentaje: float = Field(ge=0, le=100)
    cuota_actual: float = Field(gt=0)
    cuotas_pagadas: int = Field(ge=0)
    cuotas_pendientes: int = Field(ge=0)
    dias_atraso: int = Field(ge=0)
    num_convenios: int = Field(ge=0)
    proceso_judicial: bool
    edad_titular: int = Field(ge=EDAD_MINIMA)
    tipo_ingreso: TipoIngreso
    solicitud_en_evaluacion: bool
    periodo_gracia_ultimos_24_meses: bool
    cambio_fecha_ultimos_12_meses: bool
    solucion_vigente: str | None = None


class Solicitud(BaseModel):
    """Solicitud simulada: fila de la tabla solicitudes de la base local."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    numero_solicitud: str = Field(pattern=r"^SOL-\d{5}$")
    id_credito_sintetico: CodigoCredito
    solucion: str
    cuota_mensual_simulada: float | None = None
    plazo_meses: int | None = None
    documentos_pendientes: list[str]
    estado: str
    fecha_registro: str
