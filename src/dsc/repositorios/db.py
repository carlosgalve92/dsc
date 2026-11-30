"""Base de datos SQLite local con los datos ficticios del Laboratorio 4 (créditos y solicitudes)."""

import sqlite3
from contextlib import closing
from pathlib import Path

from dsc.constants.repositorios import SQL_CREATE_TABLES_FROM_SCRATCH


class BaseDatosDemo:
    """Conexiones y esquema de la base local. La comparten los repositorios de créditos y solicitudes."""

    def __init__(self, ruta_db: Path) -> None:
        self.ruta_db = ruta_db

    def conectar(self) -> sqlite3.Connection:
        conexion = sqlite3.connect(self.ruta_db)
        conexion.row_factory = sqlite3.Row
        conexion.execute("PRAGMA foreign_keys = ON")       # SQLite no valida claves foráneas por defecto
        return conexion

    def recrear(self) -> None:
        """Borra y vuelve a crear las tablas (las solicitudes primero, porque dependen de los créditos)."""
        self.ruta_db.parent.mkdir(parents=True, exist_ok=True)
        with closing(self.conectar()) as conexion:
            conexion.executescript(SQL_CREATE_TABLES_FROM_SCRATCH)
