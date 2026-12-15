"""Aprobación por pasos (dsc.hitl.pasos): el turno se detiene en los botones y continúa tras el clic."""

import asyncio
import time

import pytest
from test_aprobacion import ACTIVA, INACTIVA, crear_agente

from dsc.hitl.pasos import iniciar_turno, resolver_turno
from dsc.hitl.politica import PoliticaAprobacion

CONSULTA = "Confirmo la reprogramación de mi crédito CEF-0001 a 36 meses."


def iniciar(agente, sesion, politica=ACTIVA):
    return asyncio.run(iniciar_turno(agente, CONSULTA, sesion=sesion, politica=politica))


def resolver(agente, turno, sesion, aprobada, politica=ACTIVA):
    decisiones = {s.call_id: aprobada for s in turno.pendientes}
    return asyncio.run(resolver_turno(agente, turno, decisiones, sesion=sesion, politica=politica))


def test_el_turno_se_detiene_antes_de_ejecutar_la_tool(repositorio_creditos, repositorio_solicitudes):
    agente, registro = crear_agente(repositorio_creditos, repositorio_solicitudes, ACTIVA)
    turno = iniciar(agente, agente.create_session())
    assert turno.esperando_aprobacion and turno.texto == ""
    assert "- Solución: reprogramación" in turno.pendientes[0].descripcion()
    assert repositorio_solicitudes.listar() == [] and registro.desde(0) == []


def test_aprobar_continua_en_la_misma_traza(memoria, repositorio_creditos, repositorio_solicitudes):
    agente, registro = crear_agente(repositorio_creditos, repositorio_solicitudes, ACTIVA)
    sesion = agente.create_session()
    turno = iniciar(agente, sesion)
    time.sleep(0.02)                              # la persona tarda en hacer clic
    turno = resolver(agente, turno, sesion, True)

    assert not turno.esperando_aprobacion and "SOL-00001" in turno.texto
    assert registro.desde(0) == ["registrar_solicitud_solucion"] and len(repositorio_solicitudes.listar()) == 1
    nombres = {s.name: s for s in memoria.spans(turno.trace_id)}
    assert {"agent.execution", "agent.continuation", "hitl.approval",
            "tool.registrar_solicitud_solucion"} <= set(nombres)
    aprobacion = nombres["hitl.approval"].attributes
    assert aprobacion["hitl.decision"] == "approved" and aprobacion["hitl.automatic"] is False
    assert aprobacion["hitl.wait_ms"] >= 20 and aprobacion["hitl.approver"] == "asesor"
    assert aprobacion["hitl.reason"] == "Confirmada por el asesor."
    assert nombres["agent.execution"].attributes["agent.approvals.pending"] == 1
    assert nombres["agent.continuation"].attributes["agent.approvals.pending"] == 0


def test_rechazar_no_ejecuta_la_tool(repositorio_creditos, repositorio_solicitudes):
    agente, registro = crear_agente(repositorio_creditos, repositorio_solicitudes, ACTIVA)
    sesion = agente.create_session()
    turno = resolver(agente, iniciar(agente, sesion), sesion, False)
    assert not turno.esperando_aprobacion and turno.texto
    assert repositorio_solicitudes.listar() == [] and registro.desde(0) == []
    assert turno.resultado.resumen_decisiones()[0]["aprobada"] is False


def test_faltan_decisiones(repositorio_creditos, repositorio_solicitudes):
    agente, _ = crear_agente(repositorio_creditos, repositorio_solicitudes, ACTIVA)
    sesion = agente.create_session()
    turno = iniciar(agente, sesion)
    with pytest.raises(ValueError, match="Faltan decisiones"):
        asyncio.run(resolver_turno(agente, turno, {}, sesion=sesion, politica=ACTIVA))


def test_regla_automatica_no_muestra_botones(repositorio_creditos, repositorio_solicitudes):
    politica = PoliticaAprobacion(activa=True, tools=("registrar_solicitud_solucion",), auto_activa=True,
                                  auto_soluciones=("reprogramacion",), auto_plazo_maximo_meses=36)
    agente, _ = crear_agente(repositorio_creditos, repositorio_solicitudes, politica)
    turno = iniciar(agente, agente.create_session(), politica)
    assert not turno.esperando_aprobacion and "SOL-00001" in turno.texto
    assert turno.resultado.resumen_decisiones()[0]["automatica"] is True


def test_sin_aprobacion_el_turno_termina_en_un_paso(repositorio_creditos, repositorio_solicitudes):
    agente, _ = crear_agente(repositorio_creditos, repositorio_solicitudes, INACTIVA)
    turno = iniciar(agente, agente.create_session(), INACTIVA)
    assert not turno.esperando_aprobacion and turno.rondas == 0 and "SOL-00001" in turno.texto


def test_el_modelo_insiste_y_se_alcanza_el_limite(repositorio_creditos, repositorio_solicitudes):
    agente, _ = crear_agente(repositorio_creditos, repositorio_solicitudes, ACTIVA, siempre_pide=True)
    sesion = agente.create_session()
    turno = asyncio.run(iniciar_turno(agente, CONSULTA, sesion=sesion, politica=ACTIVA, max_rondas=2))
    for _ in range(2):
        assert turno.esperando_aprobacion
        turno = asyncio.run(resolver_turno(agente, turno, {s.call_id: False for s in turno.pendientes},
                                           sesion=sesion, politica=ACTIVA, max_rondas=2))
    assert not turno.esperando_aprobacion
    assert turno.resultado.resumen_decisiones()[-1]["motivo"].startswith("Rechazada: se alcanzó")
