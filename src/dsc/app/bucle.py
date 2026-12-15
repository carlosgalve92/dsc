"""Un único bucle de eventos para toda la app.

Streamlit vuelve a ejecutar el script en cada clic. Si cada ejecución usara asyncio.run, crearía un bucle
nuevo, y los clientes de Azure creados en un bucle anterior (conexiones HTTP asíncronas) dejarían de servir.
Por eso las corutinas se envían a un bucle que vive en un hilo propio durante toda la app.
"""

import asyncio
import threading
from collections.abc import Coroutine
from typing import Any, TypeVar

T = TypeVar("T")


class BucleAsync:
    def __init__(self) -> None:
        self._bucle = asyncio.new_event_loop()
        self._hilo = threading.Thread(target=self._bucle.run_forever, name="bucle-agente", daemon=True)
        self._hilo.start()

    def ejecutar(self, corutina: Coroutine[Any, Any, T], timeout: float | None = None) -> T:
        """Ejecuta la corutina en el bucle de la app y espera su resultado."""
        return asyncio.run_coroutine_threadsafe(corutina, self._bucle).result(timeout)

    def cerrar(self) -> None:
        self._bucle.call_soon_threadsafe(self._bucle.stop)
        self._hilo.join(timeout=5)
