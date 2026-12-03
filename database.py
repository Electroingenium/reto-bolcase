import argparse
import json
import os
from pathlib import Path

import pandas as pd
import psycopg
from psycopg.rows import dict_row

from pricing_pipeline import size_key, width_rim

ROOT = Path(__file__).resolve().parent


def connect():
    return psycopg.connect(
        os.environ.get("DATABASE_URL", "postgresql://bolcase:bolcase@127.0.0.1:55432/bolcase"),
        row_factory=dict_row,
        connect_timeout=5,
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


def export_demo_catalog():
    with connect() as db:
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        products = db.execute("""
            SELECT DISTINCT btrim(marca) AS marca, btrim(medida) AS medida
            FROM historical_offers ORDER BY marca, medida
        """).fetchall()
        clients = db.execute("""
            SELECT DISTINCT btrim(cliente) AS cliente FROM historical_offers ORDER BY cliente
        """).fetchall()
    models_by_brand = {}
    for row in products:
        models_by_brand.setdefault(row["marca"], []).append(row["medida"])
    return {"modelosPorMarca": models_by_brand, "clientes": [row["cliente"] for row in clients]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Exporta el catálogo de PostgreSQL para la demo estática.")
    parser.add_argument("command", choices=["export-demo-catalog"])
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    catalog = json.dumps(export_demo_catalog(), indent=2, ensure_ascii=False)
    if args.output is None:
        print(catalog)
    else:
        args.output.write_text(catalog + "\n", encoding="utf-8")
