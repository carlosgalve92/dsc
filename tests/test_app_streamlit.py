"""La app Streamlit de punta a punta con el modelo simulado: consulta, botones de aprobación y respuesta.

Se ejecuta con streamlit.testing (sin navegador). Los recursos de Azure se reemplazan por el agente de prueba.
"""

import pytest

pytest.importorskip("streamlit")

import streamlit as st  # noqa: E402
from streamlit.testing.v1 import AppTest  # noqa: E402
from test_aprobacion import ACTIVA, crear_agente  # noqa: E402

from dsc.app import recursos as modulo_recursos  # noqa: E402
from dsc.constants.common import PROJECT_ROOT  # noqa: E402

CONSULTA = "Confirmo la reprogramación de mi crédito CEF-0001 a 36 meses."
FUENTE = "Procedimiento sintético de atención, sección 3"
DOCUMENTOS = [{"titulo": "Procedimiento sintético de atención, tiempos de respuesta y efectos de las soluciones de pago",
               "fuente": "procedimiento_atencion_soluciones_pago.pdf"}]


@pytest.fixture
def app(monkeypatch, repositorio_creditos, repositorio_solicitudes):
    agente, registro = crear_agente(repositorio_creditos, repositorio_solicitudes, ACTIVA, fuente=FUENTE)

    async def recursos_de_prueba():
        return modulo_recursos.RecursosApp(agente=agente, politica=ACTIVA,
                                           repositorio_solicitudes=repositorio_solicitudes, registro=registro,
                                           modelo="gpt-5.6-luna", trazas="prueba", documentos=DOCUMENTOS)

    monkeypatch.setattr(modulo_recursos, "crear_recursos", recursos_de_prueba)
    st.cache_resource.clear()
    prueba = AppTest.from_file(str(PROJECT_ROOT / "app_streamlit.py"), default_timeout=30)
    prueba.run()
    assert not prueba.exception
    return prueba


def botones(app):
    return {b.label: b for b in app.button}


def textos(app):
    return " ".join(m.value for m in app.markdown) + " " + " ".join(c.value for c in app.caption)


def test_aprobar_desde_la_interfaz(app, repositorio_solicitudes):
    app.chat_input[0].set_value(CONSULTA).run()
    assert not app.exception
    assert "Confirma el registro antes de continuar" in textos(app) and "Crédito: CEF-0001" in textos(app)
    assert app.chat_input[0].disabled and repositorio_solicitudes.listar() == []

    botones(app)["Registrar solicitud"].click().run()
    assert not app.exception
    assert "SOL-00001" in textos(app) and "confirmaste el registro" in textos(app)
    assert not app.chat_input[0].disabled and "Registrar solicitud" not in botones(app)
    assert len(repositorio_solicitudes.listar()) == 1


def test_rechazar_desde_la_interfaz(app, repositorio_solicitudes):
    app.chat_input[0].set_value(CONSULTA).run()
    botones(app)["Cancelar"].click().run()
    assert not app.exception
    assert "cancelaste el registro" in textos(app) and repositorio_solicitudes.listar() == []


def test_nueva_conversacion(app):
    app.chat_input[0].set_value(CONSULTA).run()
    assert botones(app)["Nueva conversación"].disabled           # no se abandona una aprobación pendiente
    botones(app)["Cancelar"].click().run()
    botones(app)["Nueva conversación"].click().run()
    assert not app.exception and not app.chat_message


def test_borrar_solicitudes(app, repositorio_solicitudes):
    app.chat_input[0].set_value(CONSULTA).run()
    assert "Borrar solicitudes" not in botones(app)              # aún no hay solicitudes
    botones(app)["Registrar solicitud"].click().run()
    assert len(repositorio_solicitudes.listar()) == 1
    botones(app)["Borrar solicitudes"].click().run()
    assert not app.exception and repositorio_solicitudes.listar() == [] and not app.chat_message
    app.chat_input[0].set_value(CONSULTA).run()                 # la numeración vuelve a empezar
    botones(app)["Registrar solicitud"].click().run()
    assert repositorio_solicitudes.listar()[0].numero_solicitud == "SOL-00001"


def test_muestra_la_informacion_utilizada(app):
    """Lineamientos 3.2: fuentes citadas y herramientas ejecutadas, siempre visibles; sin repetir la fuente
    al final del texto."""
    app.chat_input[0].set_value(CONSULTA).run()
    botones(app)["Registrar solicitud"].click().run()
    assert not app.exception
    bloque = app.expander[0]
    # El modelo de prueba cita el procedimiento sin haber buscado en los documentos: la cita queda marcada.
    assert bloque.label == "Información utilizada: 1 fuente · 1 herramienta · ⚠ revisar citas"
    contenido = " ".join(m.value for m in bloque.markdown)
    assert FUENTE in contenido and "Registro de la solicitud SOL-00001 (reprogramación, CEF-0001)" in contenido
    assert "Procedimiento, sección 3: ⚠ no recuperada en este turno" in contenido
    respuesta = app.chat_message[1].markdown[0].value
    assert "Fuente:" not in respuesta and "SOL-00001" in respuesta


def test_detalles_tecnicos_solo_con_el_interruptor(app):
    app.chat_input[0].set_value(CONSULTA).run()
    botones(app)["Registrar solicitud"].click().run()
    assert "Traza:" not in textos(app) and "gpt-5.6-luna" not in textos(app)

    app.toggle(key="detalles_tecnicos").set_value(True).run()   # modo de pruebas
    assert not app.exception
    assert "Traza:" in textos(app) and "gpt-5.6-luna" in textos(app) and "confirmación del asesor" in textos(app)


def test_ejemplo_de_consulta(app):
    """La pantalla inicial ofrece ejemplos para el especialista; al elegir uno se envía como consulta."""
    ejemplos = [b for b in app.button if b.key and b.key.startswith("ejemplo-")]
    assert len(ejemplos) == 3
    ejemplos[0].click().run()
    assert not app.exception
    assert app.chat_message[0].markdown[0].value.startswith("El cliente tiene el crédito CEF-0001")
    assert "Confirma el registro antes de continuar" in textos(app)        # el modelo de prueba pide registrar
    assert not [b for b in app.button if b.key and b.key.startswith("ejemplo-")]
