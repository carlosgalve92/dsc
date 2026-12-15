import functools
import sqlite3

import pytest

from dsc.repositorios import SolicitudDuplicadaError
from dsc.tools.solicitudes import crear_solicitud


@pytest.fixture
def registrar(repositorio_creditos, repositorio_solicitudes):
    return functools.partial(crear_solicitud, repositorio_creditos=repositorio_creditos,
                             repositorio_solicitudes=repositorio_solicitudes)


# --- registrar_solicitud_solucion ---
def test_registro_valido(registrar):
    resultado = registrar("CEF-0001", "reprogramación", True, plazo_meses=36, documentos_recibidos=["DNI vigente"])
    assert resultado["ok"]
    assert resultado["numero_solicitud"] == "SOL-00001"
    assert resultado["tiempo_respuesta_dias_habiles"] == 2
    assert "DNI vigente" not in resultado["documentos_pendientes"]


def test_registro_sin_confirmacion(registrar):
    assert "confirmación" in registrar("CEF-0002", "reprogramación", False)["errores"][0]


def test_registro_solucion_no_permitida(registrar):
    assert "no está permitida" in registrar("CEF-0003", "reprogramación", True)["errores"][0]


def test_segunda_solicitud_del_mismo_credito(registrar):
    registrar("CEF-0001", "reprogramación", True)
    assert "ya tiene una solicitud" in registrar("CEF-0001", "cambio de fecha de pago", True)["errores"][0]


def test_numeracion_y_reinicio(registrar, repositorio_solicitudes):
    assert registrar("CEF-0001", "reprogramación", True)["numero_solicitud"] == "SOL-00001"
    assert registrar("CEF-0002", "reprogramación", True)["numero_solicitud"] == "SOL-00002"
    repositorio_solicitudes.vaciar()
    assert registrar("CEF-0003", "convenio de pago", True)["numero_solicitud"] == "SOL-00001"


def test_la_base_impide_dos_solicitudes_en_evaluacion(repositorio_solicitudes):
    datos = {"id_credito_sintetico": "CEF-0001", "solucion": "reprogramación",
             "cuota_mensual_simulada": None, "plazo_meses": None, "documentos_pendientes": []}
    repositorio_solicitudes.registrar(**datos)
    with pytest.raises(SolicitudDuplicadaError):      # el índice único actúa aunque no se valide antes
        repositorio_solicitudes.registrar(**datos)


def test_la_base_impide_solicitudes_de_creditos_inexistentes(base):
    with base.conectar() as conexion, pytest.raises(sqlite3.IntegrityError):
        conexion.execute("""INSERT INTO solicitudes (id_credito_sintetico, solucion, documentos_pendientes,
                            estado, fecha_registro) VALUES ('CEF-9999', 'reprogramación', '[]', 'x', 'x')""")


def test_pago_anticipado_no_requiere_solicitud(registrar):
    assert "no requiere solicitud" in registrar("CEF-0001", "pago anticipado", True)["errores"][0]


# --- nombres de solución sin tildes o con mayúsculas ---
@pytest.mark.parametrize("escrita", ["reprogramacion", " REPROGRAMACIÓN ", "Reprogramacíon", "reprogramación"])
def test_solucion_sin_tildes_o_con_mayusculas(registrar, escrita):
    resultado = registrar("CEF-0002", escrita, True)
    assert resultado["ok"] is True
    assert resultado["solucion"] == "reprogramación"          # se guarda el nombre oficial, con tilde


def test_consolidacion_sin_tilde(registrar):
    assert registrar("CEF-0001", "Consolidacion de deudas", True)["solucion"] == "consolidación de deudas"


def test_solucion_inexistente_sigue_rechazandose(registrar):
    assert "no reconocida" in registrar("CEF-0002", "condonacion total", True)["errores"][0]

def test_credito_inexistente_no_se_confunde_con_duplicado(repositorio_solicitudes):
    # La clave foránea falla con IntegrityError, pero no es una solicitud duplicada.
    with pytest.raises(sqlite3.IntegrityError) as error:
        repositorio_solicitudes.registrar(id_credito_sintetico="CEF-9999", solucion="reprogramación",
                                          cuota_mensual_simulada=None, plazo_meses=None, documentos_pendientes=[])
    assert error.type is sqlite3.IntegrityError


def test_la_cuota_se_recalcula_con_los_datos_del_credito(registrar, repositorio_solicitudes):
    # El LLM ya no envía la cuota: se calcula con el saldo (12,400) y la TEA (31.5 %) de CEF-0002.
    resultado = registrar("CEF-0002", "reprogramación", True, plazo_meses=30)
    assert resultado["cuota_mensual_estimada"] == pytest.approx(577.40)
    assert repositorio_solicitudes.listar()[0].cuota_mensual_simulada == pytest.approx(577.40)


def test_plazo_invalido_no_registra(registrar, repositorio_solicitudes):
    assert not registrar("CEF-0002", "reprogramación", True, plazo_meses=500)["ok"]
    assert repositorio_solicitudes.listar() == []


def test_documentos_se_reconocen_sin_tildes(registrar):
    resultado = registrar("CEF-0002", "reprogramación", True, documentos_recibidos=["dni VIGENTE", "Solicitud firmada"])
    assert resultado["documentos_pendientes"] == ["3 últimas boletas de pago"]


def test_reprogramacion_con_plazo_no_permitido_no_registra(registrar, repositorio_solicitudes):
    # CEF-0001: 22 cuotas pendientes + 24 de ampliación máxima = 46.
    resultado = registrar("CEF-0001", "reprogramación", True, plazo_meses=60)
    assert not resultado["ok"] and "46 cuotas" in resultado["errores"][0]
    assert repositorio_solicitudes.listar() == []


def test_reprogramacion_en_el_plazo_maximo_se_registra(registrar):
    resultado = registrar("CEF-0001", "reprogramación", True, plazo_meses=46)
    assert resultado["ok"] and resultado["cuota_mensual_estimada"] == pytest.approx(341.13)
