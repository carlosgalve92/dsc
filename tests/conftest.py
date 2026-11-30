"""Fixtures compartidas: una base de datos temporal para no tocar los datos del proyecto."""

import pytest

from dsc.constants.common import PROJECT_ROOT
from dsc.repositorios import BaseDatosDemo, RepositorioCreditos, RepositorioSolicitudes

RUTA_CREDITOS_DEMO = PROJECT_ROOT / "data/in/lab_04/creditos_demo.json"


@pytest.fixture
def base(tmp_path) -> BaseDatosDemo:
    """Base SQLite única (tablas creditos y solicitudes) en una carpeta temporal."""
    base = BaseDatosDemo(tmp_path / "banco_demo.db")
    base.recrear()
    return base


@pytest.fixture
def repositorio_creditos(base) -> RepositorioCreditos:
    repositorio = RepositorioCreditos(base)
    repositorio.cargar_desde_json(RUTA_CREDITOS_DEMO)
    return repositorio


@pytest.fixture
def repositorio_solicitudes(base, repositorio_creditos) -> RepositorioSolicitudes:
    # Depende de repositorio_creditos para que los créditos existan antes de registrar
    # solicitudes (la clave foránea lo exige).
    return RepositorioSolicitudes(base)
