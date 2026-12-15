"""Política de aprobación: qué Tools requieren aprobación humana y cuándo se aprueban automáticamente."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from agent_framework import Content, FunctionTool

from dsc.config import cargar_config
from dsc.constants.aprobacion import (
    APROBADOR_POLITICA,
    APROBADOR_POR_DEFECTO,
    MODO_REQUIERE_APROBACION,
    MOTIVO_APROBACION_AUTOMATICA,
)
from dsc.hitl.descripciones import describir
from dsc.utils.common import normalizar_texto


@dataclass(frozen=True)
class SolicitudAprobacion:
    """Una llamada a una Tool que espera aprobación antes de ejecutarse."""

    tool: str
    argumentos: dict[str, Any]
    call_id: str | None
    contenido: Content = field(repr=False)        # la solicitud original de Agent Framework

    @classmethod
    def desde_contenido(cls, contenido: Content) -> "SolicitudAprobacion":
        llamada = contenido.function_call
        return cls(tool=llamada.name, argumentos=dict(llamada.parse_arguments() or {}),
                   call_id=llamada.call_id, contenido=contenido)

    def resumen(self) -> str:
        """Formato técnico: nombre de la Tool y argumentos (para trazas y depuración)."""
        argumentos = ", ".join(f"{clave}={valor!r}" for clave, valor in self.argumentos.items())
        return f"{self.tool}({argumentos})"

    def descripcion(self) -> str:
        """Texto para la persona que aprueba: qué ocurrirá, en lenguaje claro (ver dsc.hitl.descripciones)."""
        return describir(self.tool, self.argumentos) or f"Ejecutar {self.resumen()}."


@dataclass(frozen=True)
class DecisionAprobacion:
    aprobada: bool
    automatica: bool
    motivo: str
    espera_ms: float = 0.0
    aprobador: str = APROBADOR_POLITICA                 # quién decidió: "cliente", ... o la política


@dataclass(frozen=True)
class PoliticaAprobacion:
    """Reglas de config/aprobacion.yaml."""

    activa: bool = False
    tools: tuple[str, ...] = ()
    aprobador: str = APROBADOR_POR_DEFECTO
    auto_activa: bool = False
    auto_soluciones: tuple[str, ...] = ()
    auto_plazo_maximo_meses: int | None = None

    @classmethod
    def desde_config(cls, config: Mapping[str, Any] | None = None) -> "PoliticaAprobacion":
        config = config if config is not None else cargar_config("aprobacion")
        automatica = config.get("aprobacion_automatica") or {}
        return cls(
            activa=bool(config.get("activa", False)),
            tools=tuple(config.get("tools") or ()),
            aprobador=config.get("aprobador") or APROBADOR_POR_DEFECTO,
            auto_activa=bool(automatica.get("activa", False)),
            auto_soluciones=tuple(normalizar_texto(s) for s in automatica.get("soluciones") or ()),
            auto_plazo_maximo_meses=automatica.get("plazo_maximo_meses"),
        )

    def requiere_aprobacion(self, nombre_tool: str) -> bool:
        return self.activa and nombre_tool in self.tools

    def decision_automatica(self, solicitud: SolicitudAprobacion) -> DecisionAprobacion | None:
        """Aprobación sin intervención humana si se cumplen todas las condiciones; None si decide una persona.

        La política solo aprueba: nunca rechaza por su cuenta.
        """
        if not self.auto_activa:
            return None
        solucion = solicitud.argumentos.get("solucion")
        plazo = solicitud.argumentos.get("plazo_meses")
        if not isinstance(solucion, str) or normalizar_texto(solucion) not in self.auto_soluciones:
            return None
        if self.auto_plazo_maximo_meses is not None and (
                not isinstance(plazo, int) or plazo > self.auto_plazo_maximo_meses):
            return None
        return DecisionAprobacion(aprobada=True, automatica=True, motivo=MOTIVO_APROBACION_AUTOMATICA)


def aplicar_politica_a_tools(tools: Iterable[FunctionTool], politica: PoliticaAprobacion) -> list[FunctionTool]:
    """Marca con approval_mode las Tools que requieren aprobación. Las demás no cambian."""
    tools = list(tools)
    for herramienta in tools:
        if politica.requiere_aprobacion(herramienta.name):
            herramienta.approval_mode = MODO_REQUIERE_APROBACION
    return tools
