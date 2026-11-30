from typing import Any

from dsc.config import cargar_config


def evaluar_chunks(chunks: list[dict[str, Any]], documentos: list[dict[str, Any]]) -> None:
    """Evalúa los chunks generados según reglas predefinidas y muestra un resumen de la evaluación."""
    limite = cargar_config("chunking")["max_caracteres"] + 250   # margen para el encabezado contextual
    # Evaluación basada en reglas
    longitudes = [len(c["text"]) for c in chunks]
    ids = [c["id"] for c in chunks]

    checks = {
        "IDs únicos": len(ids) == len(set(ids)),
        "Todos tienen encabezado de documento y sección": all(c["text"].startswith("Documento: ") for c in chunks),
        "Ningún chunk vacío (> 80 caracteres)": min(longitudes) > 80,
        f"Ningún chunk supera {limite} caracteres": max(longitudes) <= limite,
        "Metadatos solo con valores simples": all(
            isinstance(v, (str, int, float, bool)) for c in chunks for v in c["metadata"].values()
        ),
        "Todas las categorías representadas": {c["metadata"]["categoria"] for c in chunks}
            == {d["categoria"] for d in documentos},
    }
    for regla, ok in checks.items():
        print(("✅" if ok else "❌"), regla)
    promedio = sum(longitudes) // len(longitudes)
    print(f"\nLongitud mín/prom/máx: {min(longitudes)} / {promedio} / {max(longitudes)} caracteres")
