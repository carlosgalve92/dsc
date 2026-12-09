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


# --- plazo permitido según la solución (CEF-0001: 14 cuotas pagadas y 22 pendientes) ---
def test_reprogramacion_en_el_plazo_maximo(simular_credito):
    resultado = simular_credito(46, id_credito_sintetico="CEF-0001", solucion="reprogramación")
    assert resultado["ok"] and resultado["cuota_mensual"] == pytest.approx(341.13)


@pytest.mark.parametrize("plazo", [48, 60])
def test_reprogramacion_que_excede_la_ampliacion(simular_credito, plazo):
    resultado = simular_credito(plazo, id_credito_sintetico="CEF-0001", solucion="reprogramación")
    assert not resultado["ok"] and "46 cuotas" in resultado["errores"][0]


def test_reprogramacion_respeta_el_plazo_total(simular_credito, repositorio_creditos):
    credito = repositorio_creditos.obtener("CEF-0001")
    assert credito.cuotas_pagadas + 46 <= 72      # en CEF-0001 manda la ampliación de 24 meses


def test_reprogramacion_que_no_amplia(simular_credito):
    resultado = simular_credito(20, id_credito_sintetico="CEF-0001", solucion="reprogramacion")   # sin tilde
    assert not resultado["ok"] and "22 cuotas pendientes" in resultado["errores"][0]


def test_plazo_maximo_de_reprogramacion_por_plazo_total():
    from dsc.tools.simulacion import plazo_maximo_reprogramacion
    assert plazo_maximo_reprogramacion(cuotas_pagadas=14, cuotas_pendientes=22) == 46
    assert plazo_maximo_reprogramacion(cuotas_pagadas=40, cuotas_pendientes=20) == 32   # 72 − 40


@pytest.mark.parametrize("plazo, valido", [(12, True), (60, True), (6, False), (61, False)])
def test_plazo_del_refinanciamiento(simular_credito, plazo, valido):
    resultado = simular_credito(plazo, id_credito_sintetico="CEF-0001", solucion="Refinanciamiento")
    assert resultado["ok"] is valido
    if not valido:
        assert "entre 12 y 60" in resultado["errores"][0]


def test_sin_solucion_se_mantiene_el_comportamiento(simular_credito):
    assert simular_credito(60, id_credito_sintetico="CEF-0001")["ok"]
