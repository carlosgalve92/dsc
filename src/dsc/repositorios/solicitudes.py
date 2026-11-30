"""Repositorio de solicitudes simuladas (tabla solicitudes)."""

import json
import sqlite3
from contextlib import closing
from datetime import datetime

from dsc.constants.repositorios import ESTADO_EN_EVALUACION
from dsc.dominio.modelos import Solicitud
from dsc.repositorios.db import BaseDatosDemo


class SolicitudDuplicadaError(Exception):
    """El crédito ya tiene una solicitud en evaluación (lo impide el índice único de la base)."""


def _a_solicitud(fila: sqlite3.Row) -> Solicitud:
    datos = dict(fila)
    datos["numero_solicitud"] = f"SOL-{datos.pop('id'):05d}"
    datos["documentos_pendientes"] = json.loads(datos["documentos_pendientes"])
    return Solicitud.model_validate(datos)


class RepositorioSolicitudes:
    """Registra y consulta las solicitudes simuladas en la misma base que los créditos."""

    def __init__(self, base: BaseDatosDemo) -> None:
        self.base = base

    def listar(self) -> list[Solicitud]:
        with closing(self.base.conectar()) as conexion:
            filas = conexion.execute("SELECT * FROM solicitudes ORDER BY id").fetchall()
        return [_a_solicitud(fila) for fila in filas]

    def existe_en_evaluacion(self, codigo: str) -> bool:
        with closing(self.base.conectar()) as conexion:
            fila = conexion.execute(
                "SELECT 1 FROM solicitudes WHERE id_credito_sintetico = ? AND estado = ?",
                (codigo, ESTADO_EN_EVALUACION),
            ).fetchone()
        return fila is not None

    def registrar(self, *, id_credito_sintetico: str, solucion: str, cuota_mensual_simulada: float | None,
                  plazo_meses: int | None, documentos_pendientes: list[str]) -> Solicitud:
        """Inserta la solicitud y devuelve el registro con su número (generado por la base)."""
        try:
            with closing(self.base.conectar()) as conexion, conexion:
                cursor = conexion.execute(
                    """INSERT INTO solicitudes (id_credito_sintetico, solucion, cuota_mensual_simulada, plazo_meses,
                                                documentos_pendientes, estado, fecha_registro)
                       VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    (id_credito_sintetico, solucion, cuota_mensual_simulada, plazo_meses,
                     json.dumps(documentos_pendientes, ensure_ascii=False), ESTADO_EN_EVALUACION,
                     datetime.now().astimezone().isoformat(timespec="seconds")),
                )
                fila = conexion.execute("SELECT * FROM solicitudes WHERE id = ?", (cursor.lastrowid,)).fetchone()
        except sqlite3.IntegrityError as error:
            # Solo el índice único indica una solicitud duplicada; otros errores (por ejemplo, la clave
            # foránea de un crédito inexistente) se propagan tal cual para no ocultarlos.
            if "UNIQUE" not in str(error):
                raise
            raise SolicitudDuplicadaError(id_credito_sintetico) from error
        return _a_solicitud(fila)

    def vaciar(self) -> None:
        """Borra las solicitudes y reinicia la numeración (para empezar pruebas desde cero)."""
        with closing(self.base.conectar()) as conexion, conexion:
            conexion.execute("DELETE FROM solicitudes")
            conexion.execute("DELETE FROM sqlite_sequence WHERE name = 'solicitudes'")
