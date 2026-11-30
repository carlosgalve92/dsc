from typing import Annotated, Final

from pydantic import StringConstraints

PATRON_CODIGO_CREDITO: Final[str] = r"^CEF-\d{4}$"
METADATA_CODIGO_CREDITO = Annotated[str, StringConstraints(min_length=1, pattern=PATRON_CODIGO_CREDITO)]
