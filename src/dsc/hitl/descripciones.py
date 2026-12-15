"""Textos para quien confirma la acción: qué hará la Tool, en lenguaje claro y sin nombres de funciones.

Según los lineamientos del proyecto, el usuario del copiloto es el especialista de negocio (asesor). Él confirma
el registro, así que los textos se le dirigen a él y le muestran también lo que necesita verificar: si el
cliente confirmó la solicitud.

Se arman con plantillas a partir de los argumentos exactos que se ejecutarán, sin pasar por el modelo: se
confirma lo que realmente va a ocurrir, no una paráfrasis que podría diferir. Para una Tool sin plantilla se
muestra el formato técnico (nombre y argumentos).
"""

from collections.abc import Callable, Mapping
from typing import Any

Describir = Callable[[Mapping[str, Any]], str]


def _meses(valor: Any) -> str:
    return f"{valor} mes" if valor == 1 else f"{valor} meses"


def describir_registro_solicitud(argumentos: Mapping[str, Any]) -> str:
    lineas = ["Se registrará esta solicitud:",
              f"- Crédito: {argumentos.get('codigo_credito') or '(no indicado)'}",
              f"- Solución: {argumentos.get('solucion') or '(no indicada)'}"]
    if argumentos.get("plazo_meses"):
        lineas.append(f"- Plazo: {_meses(argumentos['plazo_meses'])}")
    if argumentos.get("meses_gracia"):
        lineas.append(f"- Periodo de gracia: {_meses(argumentos['meses_gracia'])}")
    documentos = argumentos.get("documentos_recibidos") or []
    lineas.append(f"- Documentos que el cliente indicó tener: {', '.join(documentos) if documentos else 'ninguno'}")
    lineas.append("- Confirmación del cliente: sí" if argumentos.get("confirmado_por_cliente")
                  else "- Confirmación del cliente: **no** (verifica con el cliente antes de registrar)")
    lineas += ["", "La solicitud quedará en evaluación: registrarla no significa que esté aprobada."]
    return "\n".join(lineas)


DESCRIPCIONES: dict[str, Describir] = {
    "registrar_solicitud_solucion": describir_registro_solicitud,
}


def describir(tool: str, argumentos: Mapping[str, Any]) -> str | None:
    """Texto claro para quien confirma, o None si la Tool no tiene plantilla."""
    plantilla = DESCRIPCIONES.get(tool)
    return plantilla(argumentos) if plantilla else None
