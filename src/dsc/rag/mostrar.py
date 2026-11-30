from collections.abc import Iterable
from typing import Any


def mostrar_fragmentos(fragmentos: Iterable[dict[str, Any]]) -> None:
    """Imprime id, categoría, procedencia y distancia de cada fragmento recuperado."""
    for item in fragmentos:
        m = item["metadata"]
        print(f"{item['id']:<16} | {m['categoria']:<22} | {m['fuente']} › {m['seccion']} "
              f"| distancia={item['distancia']:.4f}")
