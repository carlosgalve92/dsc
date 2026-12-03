from dsc.tools.capacidad_pago import evaluar_capacidad_pago


# --- validar_capacidad_pago ---
def test_capacidad_valida():
    resultado = evaluar_capacidad_pago(ingreso_neto=3000, tipo_ingreso="dependiente",
                                       cuotas_otras_deudas=0, cuota_propuesta=500)
    assert resultado["cumple"]
    assert resultado["porcentaje_endeudamiento"] == 16.7
    assert "margen_mensual" not in resultado        # sin gastos fijos no se calcula el presupuesto
    assert "recomendacion" not in resultado


def test_capacidad_tipo_invalido():
    resultado = evaluar_capacidad_pago(ingreso_neto=3000, tipo_ingreso="estudiante",
                                       cuotas_otras_deudas=0, cuota_propuesta=500)
    assert not resultado["ok"]


def test_ingreso_disponible_bajo_el_minimo():
    resultado = evaluar_capacidad_pago(ingreso_neto=2000, tipo_ingreso="dependiente",
                                       cuotas_otras_deudas=0, cuota_propuesta=750)
    assert not resultado["cumple"]
    assert resultado["ingreso_disponible"] == 1250
    assert "plazo mayor u otra solución" in resultado["recomendacion"]   # lo que indica la política


def test_limite_de_35_por_ciento_es_inclusivo():
    resultado = evaluar_capacidad_pago(ingreso_neto=4000, tipo_ingreso="independiente",
                                       cuotas_otras_deudas=400, cuota_propuesta=1000)
    assert resultado["cumple"]


def test_cumple_la_politica_pero_no_es_sostenible():
    # El caso del chat del Laboratorio 4: S/ 3,000 de ingreso, S/ 2,500 de gastos fijos y cuota de S/ 577.40.
    resultado = evaluar_capacidad_pago(ingreso_neto=3000, tipo_ingreso="dependiente", cuotas_otras_deudas=0,
                                       cuota_propuesta=577.40, gastos_fijos=2500)
    assert resultado["cumple"] and not resultado["sostenible"]
    assert resultado["margen_mensual"] == -77.40


def test_gastos_fijos_negativos():
    resultado = evaluar_capacidad_pago(ingreso_neto=3000, tipo_ingreso="dependiente", cuotas_otras_deudas=0,
                                       cuota_propuesta=500, gastos_fijos=-1)
    assert "gastos_fijos" in resultado["errores"][0]
