import functools

import pytest

from dsc.tools.elegibilidad import evaluar_elegibilidad, identificar_elegibilidad


@pytest.fixture
def identificar(repositorio_creditos):
    return functools.partial(identificar_elegibilidad, repositorio=repositorio_creditos)


def test_entrada_valida_45_dias():
    resultado = evaluar_elegibilidad(dias_atraso=45, cuotas_pagadas=10, num_convenios=0, edad=52)
    assert resultado["soluciones_permitidas"] == ["refinanciamiento", "convenio de pago"]


def test_entrada_invalida():
    resultado = evaluar_elegibilidad(dias_atraso="quince", cuotas_pagadas=-2, num_convenios=0, edad=40)
    assert not resultado["ok"]
    assert len(resultado["errores"]) == 2


def test_mas_de_120_dias_deriva():
    resultado = evaluar_elegibilidad(dias_atraso=150, cuotas_pagadas=8, num_convenios=1, edad=58)
    assert resultado["soluciones_permitidas"] == []
    assert "000-9999" in resultado["derivacion"]


def test_pocas_cuotas_y_gracia_reciente():
    resultado = evaluar_elegibilidad(dias_atraso=10, cuotas_pagadas=3, num_convenios=0, edad=38,
                                     periodo_gracia_ultimos_24_meses=True)
    assert resultado["soluciones_permitidas"] == ["refinanciamiento"]


def test_proceso_judicial_descarta_todo():
    resultado = evaluar_elegibilidad(dias_atraso=0, cuotas_pagadas=10, num_convenios=0, edad=40, proceso_judicial=True)
    assert resultado["soluciones_permitidas"] == []


def test_solucion_vigente_solo_permite_pago_anticipado():
    resultado = evaluar_elegibilidad(dias_atraso=0, cuotas_pagadas=10, num_convenios=0, edad=40,
                                     solucion_vigente="reprogramación")
    assert resultado["soluciones_permitidas"] == ["pago anticipado"]


# --- con código de crédito: los datos se leen de la base ---
def test_por_codigo_lee_los_datos_de_la_base(identificar):
    resultado = identificar("CEF-0002")
    assert resultado["ok"] and resultado["codigo_credito"] == "CEF-0002"
    assert resultado["soluciones_permitidas"] == ["reprogramación", "periodo de gracia", "refinanciamiento"]


def test_por_codigo_ignora_datos_sueltos_contradictorios(identificar):
    # Si el LLM envía además datos equivocados, manda la base.
    assert identificar("CEF-0002", dias_atraso=150, cuotas_pagadas=0, num_convenios=9, edad=90)["soluciones_permitidas"]


def test_por_codigo_inexistente(identificar):
    assert "No existe" in identificar("CEF-9999")["errores"][0]


def test_sin_codigo_ni_datos(identificar):
    resultado = identificar(dias_atraso=10)
    assert not resultado["ok"] and "código del crédito" in resultado["errores"][0]


def test_sin_codigo_con_datos_del_cliente(identificar):
    assert identificar(dias_atraso=45, cuotas_pagadas=10, num_convenios=0, edad=52)["soluciones_permitidas"] == [
        "refinanciamiento", "convenio de pago"]
