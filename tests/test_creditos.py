import json

import pytest
from pydantic import ValidationError

from dsc.constants.common import PROJECT_ROOT
from dsc.repositorios import BaseDatosDemo, RepositorioCreditos
from dsc.tools.creditos import buscar_credito


def test_entrada_valida(repositorio_creditos):
    resultado = buscar_credito("CEF-0002", repositorio=repositorio_creditos)
    assert resultado["ok"]
    assert resultado["credito"]["dias_atraso"] == 15
    assert resultado["credito"]["saldo_capital"] == 12400


def test_normaliza_espacios_y_minusculas(repositorio_creditos):
    credito = buscar_credito(" cef-0008 ", repositorio=repositorio_creditos)["credito"]
    assert credito["codigo_credito"] == "CEF-0008"


def test_formato_invalido(repositorio_creditos):
    resultado = buscar_credito("12345", repositorio=repositorio_creditos)
    assert not resultado["ok"]
    assert "Formato inválido" in resultado["errores"][0]


@pytest.mark.parametrize("valor", ["", None, 2, ["CEF-0001"]])
def test_codigo_faltante_o_de_otro_tipo(repositorio_creditos, valor):
    assert "Indica el código" in buscar_credito(valor, repositorio=repositorio_creditos)["errores"][0]


def test_registro_inexistente(repositorio_creditos):
    assert "No existe" in buscar_credito("CEF-9999", repositorio=repositorio_creditos)["errores"][0]


def test_booleanos_se_recuperan_de_sqlite(repositorio_creditos):
    assert buscar_credito("CEF-0006", repositorio=repositorio_creditos)["credito"]["proceso_judicial"] is True


def test_json_invalido_se_rechaza_al_cargar(tmp_path):
    registros = json.loads((PROJECT_ROOT / "data/in/lab_04/creditos_demo.json").read_text(encoding="utf-8"))
    registros[0]["dias_atraso"] = -3
    ruta = tmp_path / "creditos_invalidos.json"
    ruta.write_text(json.dumps(registros), encoding="utf-8")
    base = BaseDatosDemo(tmp_path / "banco_demo.db")
    base.recrear()
    with pytest.raises(ValidationError):
        RepositorioCreditos(base).cargar_desde_json(ruta)
