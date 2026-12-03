import asyncio

import pytest
from agent_framework import FunctionInvocationContext, tool

from dsc.agents.sdp_cef import get_sdp_cef_agent
from dsc.tools import crear_tools
from dsc.tools.registro import (
    RegistroInvocaciones,
    RegistroToolsMiddleware,
    resultado_como_dict,
)


def test_registro_guarda_tool_argumentos_resultado_y_error():
    registro = RegistroInvocaciones(mostrar=False)
    registro.registrar("consultar_credito_cliente", {"codigo_credito": "CEF-0002"}, {"ok": True})
    registro.registrar("consultar_credito_cliente", {"codigo_credito": "CEF-9999"},
                       {"ok": False, "errores": ["No existe"]})
    assert registro.desde(0) == ["consultar_credito_cliente", "consultar_credito_cliente"]
    assert [i["error"] for i in registro.invocaciones] == [False, True]
    assert registro.invocaciones[0]["argumentos"] == {"codigo_credito": "CEF-0002"}
    assert registro.invocaciones[1]["resultado"] == {"ok": False, "errores": ["No existe"]}
    assert len(registro) == 2


async def ejecutar_con_middleware(middleware, herramienta, argumentos):
    """Reproduce lo que hace el framework: el middleware envuelve la ejecución real de la Tool."""
    contexto = FunctionInvocationContext(function=herramienta, arguments=argumentos)

    async def call_next():
        contexto.result = await herramienta.invoke(arguments=argumentos)

    await middleware.process(contexto, call_next)
    return contexto.result


def test_el_middleware_registra_cada_tool_con_su_resultado(repositorio_creditos, repositorio_solicitudes,
                                                          monkeypatch):
    # Si alguien agrega una Tool, el middleware la registra sin tocar su código.
    from dsc.tools import conocimiento

    async def busqueda_falsa(*args, **kwargs):
        return []

    monkeypatch.setattr(conocimiento, "recuperar_fragmentos", busqueda_falsa)
    tools = crear_tools(coleccion=None, cliente_embeddings=None, repositorio_creditos=repositorio_creditos,
                        repositorio_solicitudes=repositorio_solicitudes)
    llamadas = {
        "buscar_conocimiento_soluciones_pago": {"consulta": "periodo de gracia"},
        "consultar_credito_cliente": {"codigo_credito": "CEF-0002"},
        "identificar_soluciones_elegibles": {"codigo_credito": "CEF-0002"},
        "simular_cuota": {"plazo_meses": 30, "codigo_credito": "CEF-0002"},
        "validar_capacidad_pago": {"ingreso_neto": 3000, "tipo_ingreso": "dependiente",
                                   "cuotas_otras_deudas": 0, "cuota_propuesta": 577.4},
        "registrar_solicitud_solucion": {"codigo_credito": "CEF-0002", "solucion": "reprogramación",
                                         "confirmado_por_cliente": True},
    }
    assert {t.name for t in tools} == set(llamadas)
    registro = RegistroInvocaciones(mostrar=False)
    middleware = RegistroToolsMiddleware(registro)
    for herramienta in tools:
        asyncio.run(ejecutar_con_middleware(middleware, herramienta, llamadas[herramienta.name]))

    assert registro.desde(0) == [t.name for t in tools]
    simulacion = registro.invocaciones[3]
    assert simulacion["argumentos"] == {"plazo_meses": 30, "codigo_credito": "CEF-0002"}
    assert simulacion["resultado"]["cuota_mensual"] == 577.4 and simulacion["error"] is False


def test_el_middleware_marca_error_cuando_la_tool_devuelve_ok_false(repositorio_creditos):
    registro = RegistroInvocaciones(mostrar=False)
    consulta = crear_tools(coleccion=None, cliente_embeddings=None, repositorio_creditos=repositorio_creditos,
                           repositorio_solicitudes=None)[1]
    asyncio.run(ejecutar_con_middleware(RegistroToolsMiddleware(registro), consulta, {"codigo_credito": "CEF-9999"}))
    assert registro.invocaciones[0]["error"] is True


def test_el_middleware_registra_la_excepcion_y_la_deja_pasar():
    @tool(name="falla")
    def falla(x: int) -> str:
        raise RuntimeError("servicio caído")

    registro = RegistroInvocaciones(mostrar=False)
    with pytest.raises(RuntimeError, match="servicio caído"):
        asyncio.run(ejecutar_con_middleware(RegistroToolsMiddleware(registro), falla, {"x": 1}))
    assert registro.invocaciones[0]["error"] is True
    assert "servicio caído" in registro.invocaciones[0]["resultado"]["errores"][0]


def test_resultado_como_dict_acepta_texto_json_y_texto_libre():
    assert resultado_como_dict('{"ok": true}') == {"ok": True}
    assert resultado_como_dict("sin json") == {"ok": None, "texto": "sin json"}


def test_el_agente_trae_el_middleware_de_registro():
    registro = RegistroInvocaciones(mostrar=False)
    agente = get_sdp_cef_agent(client=object(), registro=registro)
    middlewares = [m for m in agente.middleware if isinstance(m, RegistroToolsMiddleware)]
    assert len(middlewares) == 1 and middlewares[0].registro is registro
