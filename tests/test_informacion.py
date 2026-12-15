"""Resumen de las Tools ejecutadas para el bloque "Información utilizada" (dsc.app.informacion)."""

import pytest

from dsc.app.informacion import resumir_invocacion, resumir_invocaciones


def inv(tool, resultado, **argumentos):
    return {"tool": tool, "argumentos": argumentos, "resultado": {"ok": True, **resultado},
            "error": resultado.get("ok") is False}


def test_resumenes_de_las_seis_tools():
    lineas = resumir_invocaciones([
        inv("consultar_credito_cliente", {"credito": {"codigo_credito": "CEF-0001", "moneda": "PEN",
                                                      "saldo_capital": 9800.0, "cuota_actual": 566.93,
                                                      "dias_atraso": 0}}, codigo_credito="CEF-0001"),
        inv("identificar_soluciones_elegibles", {
            "soluciones_permitidas": ["reprogramación", "refinanciamiento"], "codigo_credito": "CEF-0001",
            "soluciones_descartadas": [{"solucion": "periodo de gracia", "motivo": "No aplica"}]}),
        inv("simular_cuota", {"cuota_mensual": 397.18, "plazo_total_meses": 36, "total_intereses": 4498.61,
                              "moneda": "PEN", "codigo_credito": "CEF-0001"}, solucion="reprogramación"),
        inv("validar_capacidad_pago", {"cumple": True, "porcentaje_endeudamiento": 14.2, "limite_porcentaje": 40,
                                       "sostenible": True, "margen_mensual": 902.82}),
        inv("buscar_conocimiento_soluciones_pago", {"fragmentos": [
            {"fuente": "catalogo.pdf", "seccion": "1. Reprogramación"},
            {"fuente": "catalogo.pdf", "seccion": "1. Reprogramación"},
            {"fuente": "procedimiento.pdf", "seccion": "3. Tiempos de respuesta"}]}, consulta="documentos"),
        inv("registrar_solicitud_solucion", {"numero_solicitud": "SOL-00001", "solucion": "reprogramación",
                                             "codigo_credito": "CEF-0001"}),
    ])
    assert lineas == [
        "Consulta del crédito CEF-0001: saldo S/ 9,800.00, cuota actual S/ 566.93, 0 días de atraso.",
        "Soluciones elegibles para CEF-0001: reprogramación, refinanciamiento. Descartadas: periodo de gracia.",
        "Simulación de reprogramación para CEF-0001: cuota S/ 397.18 a 36 meses, intereses totales S/ 4,498.61.",
        "Capacidad de pago: la cuota cumple la política (endeudamiento 14.2 % de un máximo de 40 %); "
        "sostenible para el presupuesto, margen S/ 902.82.",
        "Búsqueda en documentos («documentos»): 3 fragmentos de catalogo.pdf · 1. Reprogramación; "
        "procedimiento.pdf · 3. Tiempos de respuesta.",
        "Registro de la solicitud SOL-00001 (reprogramación, CEF-0001): queda en evaluación.",
    ]


def test_error_de_una_tool():
    linea = resumir_invocacion({"tool": "consultar_credito_cliente", "argumentos": {"codigo_credito": "CEF-9999"},
                                "resultado": {"ok": False, "errores": ["No existe el crédito CEF-9999."]},
                                "error": True})
    assert linea == "Consulta del crédito: devolvió un error (No existe el crédito CEF-9999.)"


def test_resultado_inesperado_no_rompe():
    assert resumir_invocacion({"tool": "simular_cuota", "resultado": {"ok": True, "cuota_mensual": "x"}}).startswith(
        "Simulación")
    assert resumir_invocacion({"tool": "otra_tool", "resultado": {"ok": True}}) == "otra_tool: ejecutada."


# ---------------------------------------------------------------- verificación de las citas

from dsc.app.informacion import secciones_citadas, verificar_citas  # noqa: E402

DOCUMENTOS = [
    {"titulo": "Catálogo sintético de soluciones de pago para créditos efectivos personales",
     "fuente": "catalogo_soluciones_pago_banco_cuy_de_oro.pdf"},
    {"titulo": "Política sintética de elegibilidad, capacidad de pago y documentación para soluciones de pago",
     "fuente": "politica_elegibilidad_soluciones_pago.pdf"},
    {"titulo": "Procedimiento sintético de atención, tiempos de respuesta y efectos de las soluciones de pago",
     "fuente": "procedimiento_atencion_soluciones_pago.pdf"},
]
POL, PROC = "politica_elegibilidad_soluciones_pago.pdf", "procedimiento_atencion_soluciones_pago.pdf"


def busqueda(*fragmentos):
    return {"tool": "buscar_conocimiento_soluciones_pago", "argumentos": {},
            "resultado": {"ok": True, "fragmentos": [{"fuente": f, "seccion": s} for f, s in fragmentos]}}


def resumen(verificacion):
    return [(s["documento"].split()[0], s["seccion"], s["recuperada"]) for v in verificacion for s in v["secciones"]]


def test_cita_no_recuperada_en_el_turno():
    """Conversación real: cita la sección 3 de la política, pero la búsqueda trajo las secciones 1, 4 y 5."""
    fuentes = ["*Política sintética de elegibilidad, capacidad de pago y documentación para soluciones de pago*, "
               "sección 3. Documentos requeridos; Procedimiento sintético de atención, tiempos de respuesta y efectos "
               "de las soluciones de pago, sección 3. Tiempos de respuesta."]
    invocaciones = [busqueda((PROC, "3. Tiempos de respuesta"), (PROC, "6. Escalamiento y reclamos"),
                             (POL, "1. Segmentación por días de atraso"), (PROC, "4. Efectos en el historial"),
                             (POL, "5. Edad y seguro de desgravamen"), (POL, "4. Restricciones generales"))]
    assert resumen(verificar_citas(fuentes, invocaciones, DOCUMENTOS)) == [
        ("Política", 3, False), ("Procedimiento", 3, True)]


def test_todas_las_citas_recuperadas():
    """Conversación real: varias secciones de dos documentos en una sola línea, todas recuperadas."""
    fuentes = ["Política sintética de elegibilidad, capacidad de pago y documentación para soluciones de pago, "
               "sección 3 «Documentos requeridos»; Procedimiento sintético de atención, tiempos de respuesta y efectos "
               "de las soluciones de pago, secciones 2 «Canales de solicitud» y 3 «Tiempos de respuesta»."]
    invocaciones = [busqueda((PROC, "3. Tiempos de respuesta"), (PROC, "2. Canales de solicitud"),
                             (POL, "3. Documentos requeridos"), (POL, "1. Segmentación por días de atraso"))]
    assert resumen(verificar_citas(fuentes, invocaciones, DOCUMENTOS)) == [
        ("Política", 3, True), ("Procedimiento", 2, True), ("Procedimiento", 3, True)]


@pytest.mark.parametrize("cita", [
    "procedimiento_atencion_soluciones_pago.pdf, sección 4 «Efectos en el historial crediticio»",
    "Procedimiento sintético de atención…, sección 4",
    "catalogo_soluciones_pago_banco_cuy_de_oro.pdf › 1. Reprogramación",
])
def test_formas_de_nombrar_el_documento(cita):
    citadas = secciones_citadas(cita, DOCUMENTOS)
    assert len(citadas) == 1 and citadas[0][1] in (1, 4)


def test_sin_busqueda_en_el_turno_nada_queda_recuperado():
    fuentes = ["Procedimiento sintético de atención, sección 3 «Tiempos de respuesta»."]
    assert resumen(verificar_citas(fuentes, [], DOCUMENTOS)) == [("Procedimiento", 3, False)]


def test_cita_que_no_se_puede_interpretar():
    assert verificar_citas(["Documentos internos del banco."], [], DOCUMENTOS) == [
        {"cita": "Documentos internos del banco.", "secciones": []}]
