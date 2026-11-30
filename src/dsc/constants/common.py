import os
from pathlib import Path
from typing import Final

# Raíz del proyecto: se puede fijar con la variable de entorno DSC_PROJECT_ROOT. Si no existe, se asume la
# estructura src/dsc/constants/common.py (instalación editable con `pip install -e .` o PYTHONPATH=src).
PROJECT_ROOT: Final[Path] = Path(os.environ.get("DSC_PROJECT_ROOT") or Path(__file__).resolve().parents[3])

RUTA_CONFIG: Final[Path] = PROJECT_ROOT / "config"
RUTA_ENV: Final[Path] = PROJECT_ROOT / ".env"
