from pathlib import Path
from typing import Final

from dsc.constants.common import PROJECT_ROOT

# La base se genera desde creditos_demo.json en cada ejecución: es una salida, no un dato de entrada.
RUTA_DB: Final[Path] = PROJECT_ROOT / "data/out/lab_04/creditos_demo.db"
ESTADO_EN_EVALUACION: Final[str] = "en evaluación"

SQL_CREATE_TABLES_FROM_SCRATCH: Final[str] = f"""
    DROP TABLE IF EXISTS solicitudes;
    DROP TABLE IF EXISTS creditos;

    CREATE TABLE creditos (
        id_credito_sintetico            TEXT PRIMARY KEY,
        descripcion_caso                TEXT    NOT NULL,
        producto                        TEXT    NOT NULL,
        moneda                          TEXT    NOT NULL,
        saldo_capital                   REAL    NOT NULL CHECK (saldo_capital > 0),
        tea_porcentaje                  REAL    NOT NULL CHECK (tea_porcentaje BETWEEN 0 AND 100),
        cuota_actual                    REAL    NOT NULL CHECK (cuota_actual > 0),
        cuotas_pagadas                  INTEGER NOT NULL CHECK (cuotas_pagadas >= 0),
        cuotas_pendientes               INTEGER NOT NULL CHECK (cuotas_pendientes >= 0),
        dias_atraso                     INTEGER NOT NULL CHECK (dias_atraso >= 0),
        num_convenios                   INTEGER NOT NULL CHECK (num_convenios >= 0),
        proceso_judicial                INTEGER NOT NULL CHECK (proceso_judicial IN (0, 1)),
        edad_titular                    INTEGER NOT NULL CHECK (edad_titular >= 18),
        tipo_ingreso                    TEXT    NOT NULL,
        solicitud_en_evaluacion         INTEGER NOT NULL CHECK (solicitud_en_evaluacion IN (0, 1)),
        periodo_gracia_ultimos_24_meses INTEGER NOT NULL CHECK (periodo_gracia_ultimos_24_meses IN (0, 1)),
        cambio_fecha_ultimos_12_meses   INTEGER NOT NULL CHECK (cambio_fecha_ultimos_12_meses IN (0, 1)),
        solucion_vigente                TEXT
    );

    CREATE TABLE solicitudes (
        id                     INTEGER PRIMARY KEY AUTOINCREMENT,
        id_credito_sintetico   TEXT    NOT NULL REFERENCES creditos (id_credito_sintetico),
        solucion               TEXT    NOT NULL,
        cuota_mensual_simulada REAL,
        plazo_meses            INTEGER,
        documentos_pendientes  TEXT    NOT NULL,          -- lista guardada como JSON
        estado                 TEXT    NOT NULL,
        fecha_registro         TEXT    NOT NULL
    );

    -- Regla de la política: un crédito no puede tener dos solicitudes en evaluación a la vez.
    CREATE UNIQUE INDEX una_solicitud_en_evaluacion_por_credito
        ON solicitudes (id_credito_sintetico) WHERE estado = '{ESTADO_EN_EVALUACION}';
"""
