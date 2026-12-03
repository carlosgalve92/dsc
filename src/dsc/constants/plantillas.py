PL_SYSTEM_PROMPT = """
ROL:
Actúa como {rol}.

OBJETIVO:
{objetivo}

CONTEXTO:
{contexto}

RESTRICCIONES:
{restricciones}

CANALES:
{canales}

RAZONAMIENTO INTERNO:
{razonamiento}

FORMATO DE SALIDA:
{formato_salida}

EJEMPLOS DE REFERENCIA:
{ejemplos}
"""

PL_SUMMARIZE_PROMPT = """
ROL:
Actúa como {rol}.

OBJETIVO:
{objetivo}

CONTEXTO:
{contexto}

INFORMACIÓN A CONSERVAR:
{conservar}

RESTRICCIONES:
{restricciones}

FORMATO DE SALIDA:
{formato_salida}

EJEMPLO DE REFERENCIA:
{ejemplo}
"""

PL_JUEZ_PROMPT = """
ROL:
Actúa como {rol}.

OBJETIVO:
{objetivo}

DATOS DE ENTRADA:
{entrada}

DIMENSIONES:
{dimensiones}

ESCALA:
{escala}

RÚBRICA POR DIMENSIÓN:
{rubrica}

REGLAS DE APLICABILIDAD Y EVIDENCIA:
{reglas}

RESTRICCIONES:
{restricciones}

FORMATO DE SALIDA:
{formato_salida}
"""
