"""Fixtures compartidas: una base de datos temporal para no tocar los datos del proyecto y los spans en memoria."""

import pytest
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider

from dsc.constants.common import PROJECT_ROOT
from dsc.observability.inspeccion import SpansEnMemoria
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


_MEMORIA = SpansEnMemoria()


@pytest.fixture(scope="session", autouse=True)
def proveedor_de_trazas():
    """OpenTelemetry solo admite un TracerProvider por proceso: se configura una vez para todos los tests."""
    proveedor = TracerProvider()
    proveedor.add_span_processor(_MEMORIA.procesador)
    trace.set_tracer_provider(proveedor)
    return proveedor


@pytest.fixture
def memoria() -> SpansEnMemoria:
    _MEMORIA.limpiar()
    return _MEMORIA
