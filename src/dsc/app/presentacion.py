"""Cómo se muestra la respuesta del agente al cliente en la app.

La fuente (documento y sección) la exige el system prompt: sirve para auditar las respuestas del RAG y para la
evaluación con el Golden Dataset (Laboratorio 5). Al cliente no le aporta, así que la app la separa del texto y
solo la muestra con los detalles técnicos activados. El agente no cambia: la respuesta completa, con la fuente,
sigue quedando en la traza (agent.output.response).

El modelo la escribe de varias formas, y todas se reconocen:
- en una línea: "Fuente: Catálogo…, sección 1";
- como rótulo seguido de una lista: "**Fuentes:**" y debajo "* Catálogo…", "* Procedimiento…";
- como título: "6. Fuentes" o "### Fuente".
"""

import re

# Rótulo al inicio de la línea: viñeta, numeración o # de título opcionales, negrita opcional y "Fuente(s)".
# Debe terminar en ":" o ser la línea completa (título): así no se toca una frase como "Fuentes de ingreso…".
# Tras los dos puntos solo se consume el cierre de la negrita del rótulo ("**Fuente:**"), no la cursiva con la que
# el agente puede abrir el título del documento ("Fuente: *Política…*").
_ROTULO = re.compile(
    r"^\s*(?:#+\s*|\d+[.)]\s*|[-*•]\s*)?[*_]*\s*fuentes?\s*[*_]*\s*(?::|$)[*_]*\s*", re.IGNORECASE)
_ITEM_LISTA = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s+")


def _limpiar(fuente: str) -> str:
    """Conserva el Markdown de la fuente (por ejemplo, el título en cursiva); si quedó un asterisco o guion bajo
    sin pareja, los quita para que no se vean sueltos."""
    fuente = fuente.strip()
    for marca in ("*", "_"):
        if fuente.count(marca) % 2:
            fuente = fuente.replace(marca, "")
    return fuente.strip()


def separar_fuente(texto: str) -> tuple[str, list[str]]:
    """Devuelve el texto para el cliente (sin la fuente) y las fuentes encontradas, sin rótulos ni viñetas."""
    cuerpo: list[str] = []
    fuentes: list[str] = []
    en_fuentes = False
    for linea in texto.splitlines():
        if _ROTULO.match(linea):
            en_fuentes = True                           # empieza el bloque de fuentes
            if resto := _limpiar(_ROTULO.sub("", linea, count=1)):
                fuentes.append(resto)
        elif en_fuentes and (not linea.strip() or _ITEM_LISTA.match(linea)):
            if linea.strip():                           # cada elemento de la lista es una fuente
                fuentes.append(_limpiar(_ITEM_LISTA.sub("", linea, count=1)))
        else:
            en_fuentes = False                          # un texto normal termina el bloque
            cuerpo.append(linea)
    return "\n".join(cuerpo).strip(), fuentes
