"""Información utilizada para generar cada respuesta, en lenguaje claro (lineamientos del proyecto, 3.2).

"La solución deberá mostrar la información utilizada para la generación de la respuesta (bases de datos,
ejecución de herramientas, consultas a otros agentes, etc.)". Aquí se resume cada Tool ejecutada en el turno a
partir del registro de invocaciones (RegistroInvocaciones): qué se consultó y el dato clave que devolvió. Los
resúmenes salen de los resultados reales de las Tools, no del texto del modelo.

Además, `verificar_citas` contrasta lo que el agente dice haber usado (su línea "Fuente:") con lo que la
búsqueda devolvió realmente en ese turno.
"""

import re
import unicodedata
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path
from typing import Any

Resumir = Callable[[Mapping[str, Any], Mapping[str, Any]], str]


def _monto(valor: Any, moneda: str | None = "PEN") -> str:
    simbolo = "S/" if moneda in (None, "PEN") else moneda
    return f"{simbolo} {valor:,.2f}" if isinstance(valor, int | float) else "—"


def _credito(argumentos: Mapping[str, Any], resultado: Mapping[str, Any]) -> str:
    return resultado.get("codigo_credito") or argumentos.get("codigo_credito") or "datos indicados por el cliente"


def _consulta_credito(argumentos: Mapping[str, Any], resultado: Mapping[str, Any]) -> str:
    c = resultado.get("credito") or {}
    moneda = c.get("moneda")
    return (f"Consulta del crédito {c.get('codigo_credito') or argumentos.get('codigo_credito')}: "
            f"saldo {_monto(c.get('saldo_capital'), moneda)}, cuota actual {_monto(c.get('cuota_actual'), moneda)}, "
            f"{c.get('dias_atraso', '—')} días de atraso.")


def _elegibilidad(argumentos: Mapping[str, Any], resultado: Mapping[str, Any]) -> str:
    permitidas = ", ".join(resultado.get("soluciones_permitidas") or []) or "ninguna"
    texto = f"Soluciones elegibles para {_credito(argumentos, resultado)}: {permitidas}."
    descartadas = [d.get("solucion") for d in resultado.get("soluciones_descartadas") or [] if d.get("solucion")]
    return f"{texto} Descartadas: {', '.join(descartadas)}." if descartadas else texto


def _simulacion(argumentos: Mapping[str, Any], resultado: Mapping[str, Any]) -> str:
    moneda = resultado.get("moneda")
    solucion = argumentos.get("solucion")
    return (f"Simulación{f' de {solucion}' if solucion else ''} para {_credito(argumentos, resultado)}: "
            f"cuota {_monto(resultado.get('cuota_mensual'), moneda)} a {resultado.get('plazo_total_meses', '—')} meses, "
            f"intereses totales {_monto(resultado.get('total_intereses'), moneda)}.")


def _capacidad(argumentos: Mapping[str, Any], resultado: Mapping[str, Any]) -> str:
    cumple = "cumple" if resultado.get("cumple") else "no cumple"
    texto = (f"Capacidad de pago: la cuota {cumple} la política (endeudamiento "
             f"{resultado.get('porcentaje_endeudamiento', '—')} % de un máximo de {resultado.get('limite_porcentaje', '—')} %)")
    if "sostenible" in resultado:
        sostenible = "sostenible" if resultado["sostenible"] else "no sostenible"
        texto += f"; {sostenible} para el presupuesto, margen {_monto(resultado.get('margen_mensual'))}"
    return texto + "."


def _conocimiento(argumentos: Mapping[str, Any], resultado: Mapping[str, Any]) -> str:
    fragmentos = resultado.get("fragmentos") or []
    consulta = argumentos.get("consulta")
    inicio = f"Búsqueda en documentos{f' («{consulta}»)' if consulta else ''}"
    if not fragmentos:
        return f"{inicio}: sin fragmentos relacionados."
    secciones = list(dict.fromkeys(f"{f.get('fuente')} · {f.get('seccion')}" for f in fragmentos))
    return f"{inicio}: {len(fragmentos)} fragmentos de {'; '.join(secciones)}."


def _registro(argumentos: Mapping[str, Any], resultado: Mapping[str, Any]) -> str:
    return (f"Registro de la solicitud {resultado.get('numero_solicitud', '—')} "
            f"({resultado.get('solucion') or argumentos.get('solucion')}, {_credito(argumentos, resultado)}): "
            "queda en evaluación.")


RESUMENES: dict[str, tuple[str, Resumir]] = {
    "consultar_credito_cliente": ("Consulta del crédito", _consulta_credito),
    "identificar_soluciones_elegibles": ("Soluciones elegibles", _elegibilidad),
    "simular_cuota": ("Simulación de cuota", _simulacion),
    "validar_capacidad_pago": ("Capacidad de pago", _capacidad),
    "buscar_conocimiento_soluciones_pago": ("Búsqueda en documentos", _conocimiento),
    "registrar_solicitud_solucion": ("Registro de solicitud", _registro),
}


def resumir_invocacion(invocacion: Mapping[str, Any]) -> str:
    """Una línea por Tool ejecutada: qué se consultó y qué devolvió (o el error)."""
    nombre = invocacion.get("tool", "")
    etiqueta, resumir = RESUMENES.get(nombre, (nombre, None))
    argumentos = invocacion.get("argumentos") or {}
    resultado = invocacion.get("resultado") or {}
    if invocacion.get("error") or resultado.get("ok") is False:
        errores = resultado.get("errores") or ["sin detalle"]
        return f"{etiqueta}: devolvió un error ({errores[0]})"
    if resumir is None:
        return f"{etiqueta}: ejecutada."
    try:
        return resumir(argumentos, resultado)
    except (AttributeError, TypeError, ValueError):     # un resultado inesperado no rompe la interfaz
        return f"{etiqueta}: ejecutada."


def resumir_invocaciones(invocaciones: Iterable[Mapping[str, Any]]) -> list[str]:
    return [resumir_invocacion(invocacion) for invocacion in invocaciones]


# ---------------------------------------------------------------- verificación de las citas

def _normalizar(texto: str) -> str:
    sin_tildes = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", sin_tildes.lower()).strip()


def _claves_documento(documento: Mapping[str, Any]) -> list[str]:
    """Formas en que el agente puede nombrar un documento: el nombre del archivo o su título (o su comienzo)."""
    titulo = _normalizar(documento.get("titulo", ""))
    archivo = _normalizar(Path(documento.get("fuente", "")).stem)
    claves = [archivo, titulo, " ".join(titulo.split()[:4]), " ".join(titulo.split()[:2])]
    return [c for c in dict.fromkeys(claves) if c]


def _numero_seccion(seccion: Any) -> int | None:
    coincidencia = re.match(r"\s*(\d+)", str(seccion or ""))
    return int(coincidencia.group(1)) if coincidencia else None


def secciones_recuperadas(invocaciones: Iterable[Mapping[str, Any]]) -> set[tuple[str, int]]:
    """(archivo, número de sección) de los fragmentos que devolvió buscar_conocimiento_soluciones_pago."""
    recuperadas = set()
    for invocacion in invocaciones:
        if invocacion.get("tool") != "buscar_conocimiento_soluciones_pago":
            continue
        for fragmento in (invocacion.get("resultado") or {}).get("fragmentos") or []:
            numero = _numero_seccion(fragmento.get("seccion"))
            if fragmento.get("fuente") and numero is not None:
                recuperadas.add((fragmento["fuente"], numero))
    return recuperadas


def secciones_citadas(cita: str, documentos: Iterable[Mapping[str, Any]]) -> list[tuple[Mapping[str, Any], int]]:
    """Documento y número de sección de cada referencia de una línea de fuente.

    Una línea puede citar varios documentos y varias secciones ("Política…, sección 3 «…»; Procedimiento…,
    secciones 2 «…» y 3 «…»"): el texto se divide donde empieza cada documento y en cada tramo se toman los
    números de sección. Los títulos y nombres de archivo de los documentos no contienen números.
    """
    texto = _normalizar(cita)
    apariciones = []
    for documento in documentos:
        for clave in _claves_documento(documento):
            posicion = texto.find(clave)
            if posicion >= 0:
                apariciones.append((posicion, posicion + len(clave), documento))
                break
    apariciones.sort(key=lambda a: a[0])
    citadas = []
    for i, (_, fin, documento) in enumerate(apariciones):
        tramo = texto[fin: apariciones[i + 1][0] if i + 1 < len(apariciones) else len(texto)]
        for numero in dict.fromkeys(int(n) for n in re.findall(r"\b(\d{1,2})\b", tramo)):
            citadas.append((documento, numero))
    return citadas


def verificar_citas(fuentes: Iterable[str], invocaciones: Iterable[Mapping[str, Any]],
                    documentos: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Para cada línea de fuente del agente, si cada sección citada está entre los fragmentos recuperados en el
    mismo turno. Una sección "no recuperada" puede venir de un turno anterior de la conversación o no tener
    respaldo: conviene revisarla. Si una línea no se puede interpretar, sus secciones quedan vacías."""
    documentos = list(documentos)
    recuperadas = secciones_recuperadas(list(invocaciones))
    verificacion = []
    for cita in fuentes:
        secciones = [{"documento": documento.get("titulo") or documento.get("fuente"), "seccion": numero,
                      "recuperada": (documento.get("fuente"), numero) in recuperadas}
                     for documento, numero in secciones_citadas(cita, documentos)]
        verificacion.append({"cita": cita, "secciones": secciones})
    return verificacion
