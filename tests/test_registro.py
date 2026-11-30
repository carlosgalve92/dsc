import asyncio
import inspect

from dsc.tools import crear_tools, registro_invocaciones
from dsc.tools.registro import RegistroInvocaciones


def test_registro_guarda_tool_argumentos_y_error():
    registro = RegistroInvocaciones(mostrar=False)
    registro.registrar("consultar_credito_cliente", {"codigo_credito": "CEF-0002"}, {"ok": True})
    registro.registrar("consultar_credito_cliente", {"codigo_credito": "CEF-9999"},
                       {"ok": False, "errores": ["No existe"]})
    assert registro.desde(0) == ["consultar_credito_cliente", "consultar_credito_cliente"]
    assert [i["error"] for i in registro.invocaciones] == [False, True]
    assert registro.invocaciones[0]["argumentos"] == {"codigo_credito": "CEF-0002"}
    assert len(registro) == 2


def test_cada_tool_se_registra_al_ejecutarse(repositorio_creditos, repositorio_solicitudes, monkeypatch):
    # Si alguien agrega una Tool y olvida registrar la invocación, esta prueba falla.
    from dsc.tools import conocimiento

    async def busqueda_falsa(*args, **kwargs):
        return []

    monkeypatch.setattr(conocimiento, "recuperar_fragmentos", busqueda_falsa)
    monkeypatch.setattr(registro_invocaciones, "mostrar", False)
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
    inicio = len(registro_invocaciones)
    for herramienta in tools:
        salida = herramienta.func(**llamadas[herramienta.name])
        if inspect.isawaitable(salida):
            asyncio.run(salida)
    assert registro_invocaciones.desde(inicio) == [t.name for t in tools]
