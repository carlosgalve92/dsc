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


def test_conocimiento_con_varias_categorias_busca_en_cada_una(llamadas):
    from dsc.config import cargar_config
    assert _buscar("tiempos y requisitos", categoria=["procedimientos", "politicas_elegibilidad"])["ok"]
    assert [ll["categoria"] for ll in llamadas] == [["procedimientos"], ["politicas_elegibilidad"]]
    assert all(ll["top_k"] == cargar_config("rag")["top_k_por_categoria"] for ll in llamadas)


def test_conocimiento_une_las_categorias_sin_repetir_y_por_cercania(monkeypatch):
    por_categoria = {
        "soluciones_pago": [_fragmento("soluciones_pago", "3. Refinanciamiento") | {"id": "a", "distancia": 0.40}],
        "procedimientos": [_fragmento("procedimientos", "4. Efectos en el historial") | {"id": "b", "distancia": 0.20},
                           _fragmento("procedimientos", "3. Tiempos") | {"id": "a", "distancia": 0.40}],
    }

    async def busqueda_falsa(*args, categoria, **kwargs):
        return por_categoria[categoria[0]]

    monkeypatch.setattr(conocimiento, "recuperar_fragmentos", busqueda_falsa)
    fragmentos = _buscar("historial", categoria=["soluciones_pago", "procedimientos"])["fragmentos"]
    assert [f["id"] for f in fragmentos] == ["b", "a"]


def test_conocimiento_con_una_categoria_usa_top_k_normal(llamadas):
    from dsc.config import cargar_config
    _buscar("historial", categoria=["procedimientos"])
    assert len(llamadas) == 1 and llamadas[0]["top_k"] == cargar_config("rag")["top_k"]


def test_descripcion_de_procedimientos_incluye_el_historial():
    from dsc.constants.conocimiento import DESCRIPCION
    assert "efectos en el historial crediticio" in DESCRIPCION and "no filtres" in DESCRIPCION
    assert "busca solo en soluciones_pago" in DESCRIPCION


def test_conocimiento_top_k_fuera_de_rango(llamadas):
    assert "top_k" in _buscar("periodo de gracia", top_k=50)["errores"][0]


def test_fallo_de_azure_no_interrumpe_el_turno(monkeypatch):
    async def azure_caido(*args, **kwargs):
        raise ConnectionError("Azure no responde")

    monkeypatch.setattr(conocimiento, "recuperar_fragmentos", azure_caido)
    resultado = _buscar("¿Cuánto dura el periodo de gracia?")
    assert not resultado["ok"] and "no está disponible" in resultado["errores"][0]
