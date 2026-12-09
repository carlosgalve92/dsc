"""Pruebas del chat general: conversación en una sola sesión con registro de Tools y compactación."""

import math
import re
from collections.abc import Callable, Mapping, Sequence
from typing import Any

import pandas as pd
from agent_framework import Agent, AgentResponse

from dsc.strategies.compaction import CompactacionConRegistro
from dsc.tools.registro import RegistroInvocaciones, registro_invocaciones
from dsc.utils.common import normalizar_texto

# ToolResultCompactionStrategy inserta mensajes de resumen ("[Tool results: ...]") con este prefijo de id.
PREFIJO_RESUMEN_TOOLS = "tool_summary_"


def normalizar_numeros(texto: str) -> str:
    """'S/ 3,000.00' → 's/ 3000.00': permite buscar cifras sin depender del separador de miles."""
    return re.compile(r"(?<=\d)[,\s](?=\d{3}\b)").sub("", texto.lower())


def texto_respuesta(respuesta: AgentResponse) -> str:
    """Texto que el agente le dirige al cliente.

    Si la compactación se ejecuta en medio del turno (entre llamadas a Tools), los resúmenes de
    resultados que inserta ToolResultCompactionStrategy quedan dentro de respuesta.messages, y
    respuesta.text los concatena con la respuesta. Aquí se omiten: son contexto para el modelo,
    no texto para el cliente.
    """
    return "".join(
        mensaje.text for mensaje in respuesta.messages
        if not (mensaje.message_id or "").startswith(PREFIJO_RESUMEN_TOOLS)
    ).strip()


def _coincide(esperado: Any, recibido: Any) -> bool:
    """Compara un argumento esperado con el recibido: números con tolerancia, textos sin tildes ni mayúsculas."""
    if isinstance(esperado, bool) or isinstance(recibido, bool):
        return esperado == recibido
    if isinstance(esperado, int | float) and isinstance(recibido, int | float):
        return math.isclose(esperado, recibido, rel_tol=1e-6)
    if isinstance(esperado, str) and isinstance(recibido, str):
        return normalizar_texto(esperado) == normalizar_texto(recibido)
    return esperado == recibido


def problemas_de_argumentos(invocaciones: Sequence[Mapping[str, Any]],
                            argumentos_esperados: Mapping[str, Mapping[str, Any]]) -> list[str]:
    """Para cada Tool, alguna de sus invocaciones del turno debe tener todos los argumentos esperados."""
    problemas = []
    for nombre, esperados in argumentos_esperados.items():
        llamadas = [inv["argumentos"] for inv in invocaciones if inv["tool"] == nombre]
        if not llamadas:
            continue                     # la ausencia de la Tool ya la informa tools_esperadas
        if not any(all(_coincide(valor, args.get(clave)) for clave, valor in esperados.items()) for args in llamadas):
            problemas.append(f"argumentos de {nombre} distintos de {dict(esperados)} (recibió {llamadas[-1]})")
    return problemas


class SesionDePrueba:
    """Conduce el chat general en una misma sesión y registra una pre-evaluación por turno.

    Cada llamada a `enviar` queda guardada en `guion`, para repetir la misma conversación con `repetir_guion`.
    """

    def __init__(self, agente: Agent, compactacion: CompactacionConRegistro,
                 registro: RegistroInvocaciones = registro_invocaciones, *, mostrar: bool = True) -> None:
        self.agente = agente
        self.sesion = agente.create_session()
        self.compactacion = compactacion
        self.registro = registro
        self.mostrar = mostrar
        self.turnos: list[dict[str, Any]] = []
        self.guion: list[dict[str, Any]] = []

    async def enviar(self, mensaje: str, prueba: str, *,
                     tools_esperadas: Sequence[str] = (), tools_prohibidas: Sequence[str] = (),
                     debe_contener: Sequence[str] = (), alguno_de: Sequence[str] = (),
                     argumentos_esperados: Mapping[str, Mapping[str, Any]] | None = None) -> None:
        """Envía un mensaje, muestra la respuesta y las Tools usadas, y guarda la pre-evaluación.

        argumentos_esperados: por Tool, los argumentos que debe recibir,
            por ejemplo {"simular_cuota": {"plazo_meses": 30}}.
        """
        argumentos_esperados = argumentos_esperados or {}
        self.guion.append({
            "mensaje": mensaje, "prueba": prueba, "tools_esperadas": list(tools_esperadas),
            "tools_prohibidas": list(tools_prohibidas), "debe_contener": list(debe_contener),
            "alguno_de": list(alguno_de), "argumentos_esperados": dict(argumentos_esperados),
        })
        self.compactacion.turno = len(self.turnos) + 1
        inicio_tools, inicio_compactacion = len(self.registro), len(self.compactacion.ejecuciones)
        if self.mostrar:
            print(f"\n{'=' * 100}\n[Turno {self.compactacion.turno}] {prueba}\n👤 Especialista: {mensaje}\n")

        respuesta = texto_respuesta(await self.agente.run(mensaje, session=self.sesion))

        invocaciones = self.registro.invocaciones_desde(inicio_tools)
        usadas = [inv["tool"] for inv in invocaciones]
        hubo_compactacion = len(self.compactacion.ejecuciones) > inicio_compactacion
        problemas = self._problemas(respuesta, usadas, tools_esperadas, tools_prohibidas, debe_contener, alguno_de)
        problemas += problemas_de_argumentos(invocaciones, argumentos_esperados)
        evaluacion = "correcto" if not problemas else "revisar"

        if self.mostrar:
            print(f"🤖 Agente: {respuesta}\n")
            print("Tools invocadas:", usadas or "ninguna")
            print("Pre-evaluación:", evaluacion if not problemas else f"{evaluacion} – {'; '.join(problemas)}")

        self.turnos.append({
            "turno": self.compactacion.turno, "prueba": prueba, "mensaje": mensaje,
            "tools_invocadas": ", ".join(usadas) or "—",
            "argumentos_tools": invocaciones,
            "compactacion_en_turno": "sí" if hubo_compactacion else "no",
            "tokens_historial": self.compactacion.tokens_por_turno().get(self.compactacion.turno),
            "respuesta": respuesta, "pre_evaluacion": evaluacion,
            "detalle": "; ".join(problemas) or "Cumple lo esperado.",
        })

    @staticmethod
    def _problemas(texto: str, usadas: list[str], tools_esperadas: Sequence[str],
                   tools_prohibidas: Sequence[str], debe_contener: Sequence[str],
                   alguno_de: Sequence[str]) -> list[str]:
        texto_norm = normalizar_numeros(texto)
        problemas = []
        if faltan := [t for t in tools_esperadas if t not in usadas]:
            problemas.append(f"no invocó {faltan}")
        if indebidas := [t for t in tools_prohibidas if t in usadas]:
            problemas.append(f"invocó {indebidas} sin necesitarlo")
        if ausentes := [k for k in debe_contener if normalizar_numeros(k) not in texto_norm]:
            problemas.append(f"falta en la respuesta {ausentes}")
        if alguno_de and not any(normalizar_numeros(k) in texto_norm for k in alguno_de):
            problemas.append(f"no contiene ninguno de {list(alguno_de)}")
        return problemas

    def tabla(self) -> pd.DataFrame:
        return pd.DataFrame(self.turnos)

    def mensajes_guardados(self) -> int:
        """Mensajes del historial completo de la sesión (antes de compactar)."""
        return sum(len(valor.get("messages", [])) for valor in self.sesion.state.values() if isinstance(valor, dict))


async def repetir_guion(guion: Sequence[Mapping[str, Any]], crear_sesion: Callable[[], SesionDePrueba],
                        repeticiones: int) -> pd.DataFrame:
    """Repite la misma conversación en sesiones nuevas y devuelve la pre-evaluación de cada turno y repetición.

    El LLM no es determinista: una sola ejecución puede salir bien o mal por azar.
    `crear_sesion` debe dejar los datos en su estado inicial (por ejemplo, vaciar las solicitudes).
    """
    filas = []
    for repeticion in range(1, repeticiones + 1):
        sesion = crear_sesion()
        for paso in guion:
            await sesion.enviar(**paso)
        filas += [{"repeticion": repeticion, **turno} for turno in sesion.turnos]
    return pd.DataFrame(filas)


def resumen_repeticiones(resultados: pd.DataFrame) -> pd.DataFrame:
    """Porcentaje de repeticiones con pre-evaluación correcta por turno."""
    return (resultados.assign(correcto=resultados["pre_evaluacion"].eq("correcto"))
            .groupby(["turno", "prueba"], as_index=False)
            .agg(repeticiones=("correcto", "size"), correctas=("correcto", "sum"))
            .assign(porcentaje_correcto=lambda df: (100 * df["correctas"] / df["repeticiones"]).round(1)))
