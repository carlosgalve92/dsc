"""Repositorio de créditos ficticios (tabla creditos)."""

import json
from contextlib import closing
from pathlib import Path

from dsc.dominio.modelos import Credito
from dsc.repositorios.db import BaseDatosDemo


class RepositorioCreditos:
    """Lee y carga los créditos ficticios de la base local."""

    def __init__(self, base: BaseDatosDemo) -> None:
        self.base = base

    def cargar_desde_json(self, ruta_json: Path) -> int:
        """Inserta los datos semilla; valida cada registro con Pydantic antes de insertarlo."""
        with open(ruta_json, encoding="utf-8") as archivo:
            creditos = [Credito.model_validate(registro) for registro in json.load(archivo)]

        campos = list(Credito.model_fields)
        sql_insertar = f"INSERT INTO creditos ({', '.join(campos)}) VALUES ({', '.join('?' * len(campos))})"
        with closing(self.base.conectar()) as conexion, conexion:   # el segundo "conexion" hace commit o rollback
            conexion.executemany(sql_insertar, [tuple(c.model_dump().values()) for c in creditos])
        return len(creditos)

    def obtener(self, codigo: str) -> Credito | None:
        """Devuelve el crédito con ese código o None. La consulta es parametrizada."""
        with closing(self.base.conectar()) as conexion:
            fila = conexion.execute(
                "SELECT * FROM creditos WHERE id_credito_sintetico = ?", (codigo,)
            ).fetchone()
        return Credito.model_validate(dict(fila)) if fila is not None else None   # 0/1 → bool
