"""Copia local de los spans para documentar cada traza en el notebook.

Application Insights recibe los spans por lotes y tarda unos minutos en mostrarlos. Este procesador guarda
además una copia en memoria, para ver en el notebook, en cuanto termina la consulta, los mismos spans y
atributos que después se comprueban (y se capturan) en el portal.
"""

import json
from typing import Any

import pandas as pd
from opentelemetry.sdk.trace import ReadableSpan
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from dsc.constants.telemetria import PREFIJOS_ATRIBUTOS_PROPIOS


def _hex(valor: int, ancho: int) -> str:
    return format(valor, f"0{ancho}x")


def _es_llamada_al_modelo(span: ReadableSpan) -> bool:
    """Spans automáticos de Agent Framework para cada llamada al modelo (operación "chat")."""
    return (span.attributes or {}).get("gen_ai.operation.name") == "chat" or span.name.startswith("chat ")


class SpansEnMemoria:
    """Procesador de spans en memoria. Se pasa a configurar_telemetria(span_processors=[...].procesador)."""

    def __init__(self) -> None:
        self.exportador = InMemorySpanExporter()
        self.procesador = SimpleSpanProcessor(self.exportador)

    def spans(self, trace_id: str) -> list[ReadableSpan]:
        """Spans terminados de una traza, en orden de inicio."""
        return sorted((s for s in self.exportador.get_finished_spans() if _hex(s.context.trace_id, 32) == trace_id),
                      key=lambda s: s.start_time or 0)

    def _niveles(self, spans: list[ReadableSpan]) -> dict[int, int]:
        padres = {s.context.span_id: (s.parent.span_id if s.parent else None) for s in spans}
        niveles: dict[int, int] = {}

        def nivel(span_id: int) -> int:
            if span_id not in niveles:
                padre = padres.get(span_id)
                niveles[span_id] = 0 if padre not in padres else nivel(padre) + 1
            return niveles[span_id]

        for span_id in padres:
            nivel(span_id)
        return niveles

    def arbol(self, trace_id: str) -> str:
        """Jerarquía de la traza, como en el diagrama del laboratorio, con la duración de cada span."""
        spans = self.spans(trace_id)
        niveles = self._niveles(spans)
        lineas = [f"Trace: {trace_id}"]
        for span in spans:
            sangria = "    " * niveles[span.context.span_id]
            lineas.append(f"{sangria}└── {span.name}  ({self.duracion_ms(span)} ms)")
        return "\n".join(lineas)

    @staticmethod
    def duracion_ms(span: ReadableSpan) -> float | None:
        if span.start_time is None or span.end_time is None:
            return None
        return round((span.end_time - span.start_time) / 1e6, 2)

    def tabla(self, trace_id: str, prefijos: tuple[str, ...] = PREFIJOS_ATRIBUTOS_PROPIOS) -> pd.DataFrame:
        """Una fila por span: nivel, nombre, span ID, duración, estado y atributos (propios y de GenAI)."""
        spans = self.spans(trace_id)
        niveles = self._niveles(spans)
        return pd.DataFrame([{
            "nivel": niveles[s.context.span_id],
            "span": s.name,
            "span_id": _hex(s.context.span_id, 16),
            "duracion_ms": self.duracion_ms(s),
            "estado": s.status.status_code.name,
            "atributos": {k: v for k, v in (s.attributes or {}).items() if k.startswith(prefijos)},
        } for s in spans])

    def atributos(self, trace_id: str, nombre: str) -> list[dict[str, Any]]:
        """Atributos de los spans con ese nombre en la traza (por ejemplo, "rag.retrieval")."""
        return [dict(s.attributes or {}) for s in self.spans(trace_id) if s.name == nombre]

    def mostrar_atributos(self, trace_id: str, nombre: str) -> str:
        """Atributos de los spans con ese nombre, como JSON legible."""
        return json.dumps(self.atributos(trace_id, nombre), ensure_ascii=False, indent=2, default=list)

    def mostrar_prueba(self, ejecucion: Any, spans: tuple[str, ...] = ("agent.execution",)) -> None:
        """Imprime la documentación de una prueba: pregunta, respuesta, Trace ID, jerarquía y atributos.

        ejecucion: el resultado de dsc.observability.agente.ejecutar_agente.
        spans: nombres de los spans cuyos atributos se muestran (por ejemplo, "rag.retrieval").
        """
        print(f"Pregunta: {ejecucion.consulta}\n")
        print(f"Respuesta: {ejecucion.texto}\n")
        print(f"Trace ID: {ejecucion.trace_id}")
        print(f"Duración: {ejecucion.duracion_ms} ms | Tools: {ejecucion.tools or 'ninguna'} | "
              f"Tokens: {ejecucion.tokens or 'no informados'}\n")
        print(self.arbol(ejecucion.trace_id), "\n")
        for nombre in spans:
            encontrados = self.atributos(ejecucion.trace_id, nombre)
            if not encontrados:
                print(f"[{nombre}] no aparece en esta traza.\n")
            for indice, atributos in enumerate(encontrados, start=1):
                propios = {k: v for k, v in atributos.items() if k.startswith(PREFIJOS_ATRIBUTOS_PROPIOS)}
                sufijo = f" ({indice} de {len(encontrados)})" if len(encontrados) > 1 else ""
                print(f"[{nombre}{sufijo}]")
                print(json.dumps(propios, ensure_ascii=False, indent=2, default=list), "\n")

    def desglose_latencias(self, trazas: dict[str, str]) -> pd.DataFrame:
        """Tiempo de cada componente por traza: total del agente, modelo, Tools (sin el RAG) y RAG.

        trazas: {nombre de la prueba: trace_id}. El tiempo del RAG incluye el embedding de la consulta en Azure
        (rag_embedding_ms) y la búsqueda en ChromaDB; el de las Tools excluye la Tool de conocimiento, cuyo tiempo
        es casi todo RAG.
        """
        filas = []
        for prueba, trace_id in trazas.items():
            spans = self.spans(trace_id)
            rag = [s for s in spans if s.name == "rag.retrieval"]
            # Cada llamada al modelo aparece como dos spans "chat" anidados (Agent Framework y el cliente de
            # OpenAI): se cuenta solo el exterior para no duplicar el tiempo.
            por_id = {s.context.span_id: s for s in spans}
            modelo = [s for s in spans if _es_llamada_al_modelo(s)
                      and not (s.parent and s.parent.span_id in por_id and _es_llamada_al_modelo(por_id[s.parent.span_id]))]
            embeddings = [s for s in spans if s.name.startswith("embeddings")
                          and any(self._desciende(s, r, spans) for r in rag)]
            tools = [s for s in spans if s.name.startswith("tool.")
                     and not any(self._desciende(r, s, spans) for r in rag)]
            filas.append({
                "prueba": prueba,
                "agente_total_ms": self._suma([s for s in spans if s.name == "agent.execution"]),
                "modelo_ms": self._suma(modelo),
                "llamadas_modelo": len(modelo),
                "tools_sin_rag_ms": self._suma(tools),
                "rag_ms": self._suma(rag),
                "rag_embedding_ms": self._suma(embeddings),
                "busquedas_rag": len(rag),
            })
        return pd.DataFrame(filas)

    @classmethod
    def _suma(cls, spans: list[ReadableSpan]) -> float:
        return round(sum(cls.duracion_ms(s) or 0 for s in spans), 2)

    @staticmethod
    def _desciende(span: ReadableSpan, ancestro: ReadableSpan, spans: list[ReadableSpan]) -> bool:
        por_id = {s.context.span_id: s for s in spans}
        actual: ReadableSpan | None = span
        while actual is not None and actual.parent is not None:
            if actual.parent.span_id == ancestro.context.span_id:
                return True
            actual = por_id.get(actual.parent.span_id)
        return False

    def limpiar(self) -> None:
        self.exportador.clear()
