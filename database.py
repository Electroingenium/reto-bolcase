import os
from pathlib import Path

import pandas as pd
import psycopg
from openpyxl import load_workbook
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from pricing_pipeline import CONFIG, cargar_mercado, cargar_ofertas, size_key, width_rim

ROOT = Path(__file__).resolve().parent
WORKBOOKS = (
    CONFIG["ofertas"], "tarifas_bolcase.xlsx", "pipeline_resultados.xlsx", "knn_pvp_resultados.xlsx",
)


def connect():
    return psycopg.connect(
        os.environ.get("DATABASE_URL", "postgresql://bolcase:bolcase@127.0.0.1:55432/bolcase"),
        row_factory=dict_row,
        connect_timeout=5,
    )


def workbook_rows(path):
    book = load_workbook(ROOT / path, read_only=True, data_only=True)
    try:
        for sheet in book:
            rows = iter(sheet.values)
            headers = next(rows)
            for number, cells in enumerate(rows, start=2):
                if all(value is None for value in cells):
                    continue
                data = {
                    str(header or f"columna_{index}"): value.isoformat() if hasattr(value, "isoformat") else value
                    for index, (header, value) in enumerate(zip(headers, cells), start=1)
                    if header is not None or value is not None
                }
                yield path, sheet.title, number, Jsonb(data)
    finally:
        book.close()


def seed():
    with connect() as db, db.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(748415)")
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS example_rows (
                workbook text NOT NULL, sheet text NOT NULL, row_number integer NOT NULL,
                data jsonb NOT NULL, PRIMARY KEY (workbook, sheet, row_number)
            );
            CREATE TABLE IF NOT EXISTS historical_offers (
                id integer PRIMARY KEY, fecha date NOT NULL, medida text NOT NULL, marca text NOT NULL,
                cliente text NOT NULL, pcompra double precision NOT NULL, pvp double precision NOT NULL,
                resultado text NOT NULL
            );
            CREATE TABLE IF NOT EXISTS market_indices (
                mes date PRIMARY KEY, ipc double precision, caucho double precision
            );
            CREATE TABLE IF NOT EXISTS quotes (
                id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                created_at timestamptz NOT NULL DEFAULT now(),
                fecha date NOT NULL, medida text NOT NULL, marca text NOT NULL, cliente text NOT NULL,
                pcompra double precision NOT NULL, result jsonb NOT NULL
            );
        """)
        for path in WORKBOOKS:
            cursor.execute("DELETE FROM example_rows WHERE workbook = %s", (path,))
            cursor.executemany("INSERT INTO example_rows VALUES (%s, %s, %s, %s)", workbook_rows(path))
        history = cargar_ofertas(ROOT / CONFIG["ofertas"])
        cursor.execute("DELETE FROM historical_offers")
        cursor.executemany(
            "INSERT INTO historical_offers VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
            (
                (number, row.FECHA.date(), row.MEDIDA, row.MARCA, row.CLIENTE,
                 float(row.PCOMPRA), float(row.PVP), row.RESULTADO)
                for number, row in enumerate(history.itertuples(index=False), start=1)
            ),
        )
        market = cargar_mercado(ROOT / CONFIG["mercado"])
        if market is not None:
            cursor.execute("DELETE FROM market_indices")
            cursor.executemany(
                "INSERT INTO market_indices VALUES (%s, %s, %s)",
                (
                    (month.start_time.date(), None if pd.isna(ipc) else float(ipc),
                     None if pd.isna(rubber) else float(rubber))
                    for month, ipc, rubber in market[["IPC", "CAUCHO"]].itertuples()
                ),
            )


def pricing_data(db, fecha):
    offers = db.execute(
        "SELECT * FROM historical_offers WHERE fecha < %s ORDER BY id", (fecha,)
    ).fetchall()
    market = db.execute("SELECT * FROM market_indices ORDER BY mes").fetchall()
    indices = pd.DataFrame(market, columns=["mes", "ipc", "caucho"]).set_index("mes")
    indices.index = pd.PeriodIndex(indices.index, freq="M")
    if not offers:
        return pd.DataFrame(), indices.rename(columns=str.upper)
    hist = pd.DataFrame(offers).rename(columns=str.upper)
    hist["FECHA"] = pd.to_datetime(hist["FECHA"])
    hist["KEY"] = hist["MEDIDA"].map(size_key)
    hist[["ANCHO", "LLANTA"]] = pd.DataFrame(hist["KEY"].map(width_rim).tolist())
    hist["ES_ITR"] = hist["MARCA"].eq("ITR").astype(int)
    hist["MARKUP"] = hist["PVP"] / hist["PCOMPRA"] - 1
    return hist, indices.rename(columns=str.upper)


if __name__ == "__main__":
    seed()
