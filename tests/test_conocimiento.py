import asyncio

import pytest

from dsc.tools import conocimiento


def _buscar(consulta, **kwargs):
    return asyncio.run(conocimiento.buscar_en_conocimiento(consulta, coleccion=None, cliente_embeddings=None, **kwargs))


def _fragmento(categoria="soluciones_pago", seccion="2. Periodo de gracia"):
    return {"id": "doc_001_chunk_3", "text": "…", "distancia": 0.27,
            "metadata": {"fuente": "catalogo.pdf", "seccion": seccion, "categoria": categoria}}


@pytest.fixture
def llamadas(monkeypatch):
    registro = []

    async def busqueda_falsa(*args, **kwargs):
        registro.append(kwargs)
        return [_fragmento()]

    monkeypatch.setattr(conocimiento, "recuperar_fragmentos", busqueda_falsa)
    return registro


# --- buscar_conocimiento_soluciones_pago (sin Azure: se reemplaza la búsqueda) ---
def test_conocimiento_valida_antes_de_buscar(llamadas):
    resultado = _buscar("  ")
    assert not resultado["ok"]
    assert llamadas == []          # no se llamó a ChromaDB ni a Azure


def test_conocimiento_categoria_invalida(llamadas):
    assert "categoria" in _buscar("periodo de gracia", categoria="tarjetas")["errores"][0]
    assert "categoria" in _buscar("periodo de gracia", categoria=["procedimientos", "tarjetas"])["errores"][0]


def test_conocimiento_devuelve_fuente_y_seccion(llamadas):
    assert _buscar("¿Cuánto dura el periodo de gracia?")["fragmentos"][0]["seccion"] == "2. Periodo de gracia"


def test_conocimiento_usa_top_k_y_umbral_de_rag_yaml(llamadas):
    from dsc.config import cargar_config
    _buscar("¿Cuánto dura el periodo de gracia?")
    assert llamadas[0]["top_k"] == cargar_config("rag")["top_k"]
    assert llamadas[0]["umbral_distancia"] == cargar_config("rag")["umbral_distancia"]


def test_conocimiento_acepta_varias_categorias(llamadas):
    assert _buscar("tiempos y requisitos", categoria=["procedimientos", "politicas_elegibilidad"])["ok"]
    assert llamadas[0]["categoria"] == ["procedimientos", "politicas_elegibilidad"]


def test_conocimiento_top_k_fuera_de_rango(llamadas):
    assert "top_k" in _buscar("periodo de gracia", top_k=50)["errores"][0]


def test_fallo_de_azure_no_interrumpe_el_turno(monkeypatch):
    async def azure_caido(*args, **kwargs):
        raise ConnectionError("Azure no responde")

    monkeypatch.setattr(conocimiento, "recuperar_fragmentos", azure_caido)
    resultado = _buscar("¿Cuánto dura el periodo de gracia?")
    assert not resultado["ok"] and "no está disponible" in resultado["errores"][0]
