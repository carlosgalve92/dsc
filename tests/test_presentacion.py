"""La app oculta al cliente la línea "Fuente:" de las respuestas (dsc.app.presentacion)."""

import pytest

from dsc.app.presentacion import separar_fuente

RESPUESTA = ("La consolidación de deudas no tiene comisión de evaluación. Está sujeta a evaluación crediticia.\n"
             "Fuente: Procedimiento sintético de atención, sección 5 «Costos asociados».")


def test_separa_la_linea_de_fuente():
    cuerpo, fuentes = separar_fuente(RESPUESTA)
    assert cuerpo == "La consolidación de deudas no tiene comisión de evaluación. Está sujeta a evaluación crediticia."
    assert fuentes == ["Procedimiento sintético de atención, sección 5 «Costos asociados»."]


@pytest.mark.parametrize("linea", ["**Fuente:** Guía, sección 2", "Fuentes: Guía, sección 2", "  fuente: Guía, sección 2"])
def test_variantes_de_formato(linea):
    cuerpo, fuentes = separar_fuente(f"Texto.\n\n{linea}")
    assert cuerpo == "Texto." and fuentes == ["Guía, sección 2"]


def test_sin_fuente_no_cambia_el_texto():
    texto = "Tu solicitud SOL-00001 queda en evaluación.\n\n- La fuente de ingresos se revisará."
    assert separar_fuente(texto) == (texto, [])          # "fuente" en medio de una frase no se toca


AVISO = ("5. Aviso\nLas cuotas son estimaciones referenciales y dependen de la evaluación crediticia.")
CATALOGO = "Catálogo sintético de soluciones de pago, secciones 1 «Reprogramación» y 3 «Refinanciamiento»."
PROCEDIMIENTO = "Procedimiento sintético de atención, secciones 2 «Canales de solicitud» y 3 «Tiempos de respuesta»."


@pytest.mark.parametrize("rotulo", ["Fuentes:", "**Fuentes:**", "Fuente:", "6. Fuentes", "### Fuentes", "**Fuentes**"])
def test_rotulo_seguido_de_lista(rotulo):
    """Caso visto con gpt-5.6-luna: el rótulo en una línea y las fuentes como viñetas debajo."""
    texto = f"{AVISO}\n\n{rotulo}\n\n* {CATALOGO}\n* {PROCEDIMIENTO}"
    cuerpo, fuentes = separar_fuente(texto)
    assert cuerpo == AVISO and fuentes == [CATALOGO, PROCEDIMIENTO]


def test_las_listas_del_cuerpo_no_se_tocan():
    texto = f"Opciones:\n- Reprogramación\n- Refinanciamiento\n\nFuente: {CATALOGO}\n\nCualquier duda, aquí estoy."
    cuerpo, fuentes = separar_fuente(texto)
    assert cuerpo == "Opciones:\n- Reprogramación\n- Refinanciamiento\n\nCualquier duda, aquí estoy."
    assert fuentes == [CATALOGO]


def test_frase_que_empieza_con_fuentes_no_es_un_rotulo():
    texto = "Fuentes de ingreso: necesitamos saber si eres dependiente o independiente."
    assert separar_fuente(texto) == (texto, [])


@pytest.mark.parametrize("linea", [
    "Fuente: *Política sintética de elegibilidad, capacidad de pago y documentación para soluciones de pago*, "
    "sección 3 «Documentos requeridos».",
    "**Fuente:** *Política sintética de elegibilidad, capacidad de pago y documentación para soluciones de pago*, "
    "sección 3 «Documentos requeridos».",
])
def test_titulo_en_cursiva_se_conserva_completo(linea):
    _, fuentes = separar_fuente(f"Texto.\n\n{linea}")
    assert fuentes == ["*Política sintética de elegibilidad, capacidad de pago y documentación para soluciones de "
                       "pago*, sección 3 «Documentos requeridos»."]


def test_asterisco_sin_pareja_se_quita():
    _, fuentes = separar_fuente("Texto.\nFuentes:\n* Política sintética de elegibilidad*, sección 3.")
    assert fuentes == ["Política sintética de elegibilidad, sección 3."]
