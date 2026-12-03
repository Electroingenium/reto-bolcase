"""Download the natural rubber price from official sources into mercado.csv (column CAUCHO, EUR/kg).

- Rubber: IMF Primary Commodity Prices, "Global price of Rubber" (PRUBB), US cents per pound,
  monthly, via FRED series PRUBBUSDM (no API key needed).
- Currency: ECB reference rate USD per EUR, monthly average (EXR/M.USD.EUR.SP00.A).
CAUCHO = cents/lb / 100 * 2.20462 lb/kg / (USD per EUR). Other columns of mercado.csv are kept.
Re-run monthly to pick up new data.
"""
import io
import requests
import pandas as pd

CSV = "mercado.csv"
DESDE = "2025-01"
FRED = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id=PRUBBUSDM&cosd={DESDE}-01"
ECB = f"https://data-api.ecb.europa.eu/service/data/EXR/M.USD.EUR.SP00.A?startPeriod={DESDE}&format=csvdata"
LB_PER_KG = 2.20462
HEADER = ("# Monthly market indices for pricing_pipeline.py. Empty cells are ignored.\n"
          "# IPC = Spain CPI general index, INE series IPC290751 (base 2025=100), filled by fetch_ipc.py.\n"
          "# CAUCHO = natural rubber, EUR/kg: IMF PRUBB (via FRED PRUBBUSDM) / ECB USD-EUR rate, "
          "filled by fetch_caucho.py.\n")


def get_csv(url):
    r = requests.get(url, timeout=60)  # FRED drops requests with a browser User-Agent
    r.raise_for_status()
    return pd.read_csv(io.StringIO(r.text))


def fetch_caucho():
    rub = get_csv(FRED)
    rub = pd.Series(rub["PRUBBUSDM"].values, index=pd.PeriodIndex(rub["observation_date"], freq="M"))
    fx = get_csv(ECB)
    fx = pd.Series(fx["OBS_VALUE"].values, index=pd.PeriodIndex(fx["TIME_PERIOD"], freq="M"))
    usd_kg = pd.to_numeric(rub, errors="coerce") / 100 * LB_PER_KG
    return (usd_kg / fx.reindex(usd_kg.index)).dropna().round(4).rename("CAUCHO")


def write_column(series, csv=CSV, header=HEADER):
    try:
        m = pd.read_csv(csv, comment="#")
        m["MES"] = pd.PeriodIndex(m["MES"], freq="M")
        m = m.set_index("MES")
    except FileNotFoundError:
        m = pd.DataFrame(columns=["IPC", "CAUCHO"])
    m = m.reindex(m.index.union(series.index))
    m[series.name] = series
    m.index.name = "MES"
    with open(csv, "w", encoding="utf-8", newline="") as f:
        f.write(header)
        m.to_csv(f)


if __name__ == "__main__":
    c = fetch_caucho()
    write_column(c)
    print(f"CAUCHO (EUR/kg) {c.index.min()} .. {c.index.max()} ({len(c)} months) written to {CSV}")
