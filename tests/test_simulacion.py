import functools

import pytest

from dsc.tools.simulacion import calcular_cuota, simular


@pytest.fixture
def simular_credito(repositorio_creditos):
    return functools.partial(simular, repositorio=repositorio_creditos)


# --- simular_cuota ---
def test_cuota_valida():
    resultado = calcular_cuota(saldo=12400, tea_porcentaje=31.5, plazo_meses=30)
    assert resultado["cuota_mensual"] == pytest.approx(577.40)
    assert resultado["total_intereses"] == pytest.approx(4921.90)


def test_cuota_entrada_invalida():
    resultado = calcular_cuota(saldo=-500, tea_porcentaje=31.5, plazo_meses=100)
    assert not resultado["ok"]
    assert len(resultado["errores"]) == 2


def test_cuota_con_tres_meses_de_gracia():
    con_gracia = calcular_cuota(saldo=12400, tea_porcentaje=31.5, plazo_meses=18, meses_gracia=3)
    sin_gracia = calcular_cuota(saldo=12400, tea_porcentaje=31.5, plazo_meses=18)
    assert con_gracia["cuota_durante_gracia"] < con_gracia["cuota_mensual"]
    assert con_gracia["cuota_mensual"] > sin_gracia["cuota_mensual"]


def test_monto_adicional_mayor_al_20_por_ciento():
    resultado = calcular_cuota(saldo=7600, tea_porcentaje=35.0, plazo_meses=36, monto_adicional=2000)
    assert "20 %" in resultado["errores"][0]


def test_tea_cero():
    assert calcular_cuota(saldo=1200, tea_porcentaje=0, plazo_meses=12)["cuota_mensual"] == 100


# --- con código de crédito: el saldo y la TEA se leen de la base ---
def test_por_codigo_usa_saldo_y_tea_del_credito(simular_credito):
    resultado = simular_credito(30, id_credito_sintetico="CEF-0002")
    assert resultado["ok"] and resultado["cuota_mensual"] == pytest.approx(577.40)
    assert resultado["capital_financiado"] == 12400 and resultado["tea_porcentaje"] == 31.5


def test_por_codigo_inexistente(simular_credito):
    assert "No existe" in simular_credito(30, id_credito_sintetico="CEF-9999")["errores"][0]


def test_sin_codigo_ni_saldo(simular_credito):
    assert "saldo y la TEA" in simular_credito(30)["errores"][0]
