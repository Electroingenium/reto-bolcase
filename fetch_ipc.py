"""Download Spain's CPI (IPC) general index from INE's official API into mercado.csv.

Series IPC290751 = "Nacional. Indice general. Indice." (base 2025, ECOICOP v2), INE table 76125.
The older base-2021 series (IPC251852) stops at December 2025, so it isn't used.
Only the IPC column is overwritten; the CAUCHO column is kept. Re-run monthly to pick up new data.
"""
import requests
import pandas as pd

SERIE = "IPC290751"
URL = f"https://servicios.ine.es/wstempus/js/ES/DATOS_SERIE/{SERIE}"
CSV = "mercado.csv"
DESDE = "20250101"
HEADER = ("# Monthly market indices for pricing_pipeline.py. Empty cells are ignored.\n"
          f"# IPC = Spain CPI general index, INE series {SERIE} (base 2025=100), filled by fetch_ipc.py.\n"
          "# CAUCHO = natural rubber, EUR/kg: IMF PRUBB (via FRED PRUBBUSDM) / ECB USD-EUR rate, "
          "filled by fetch_caucho.py.\n")


def fetch_ipc():
    r = requests.get(URL, params={"date": f"{DESDE}:20991231"}, timeout=30)
    r.raise_for_status()
    data = r.json()["Data"]
    return pd.Series({pd.Period(year=x["Anyo"], month=x["FK_Periodo"], freq="M"): x["Valor"] for x in data},
                     name="IPC").sort_index()


if __name__ == "__main__":
    ipc = fetch_ipc()
    try:
        m = pd.read_csv(CSV, comment="#")
        m["MES"] = pd.PeriodIndex(m["MES"], freq="M")
        m = m.set_index("MES")
    except FileNotFoundError:
        m = pd.DataFrame(columns=["IPC", "CAUCHO"])
    m = m.reindex(m.index.union(ipc.index))
    m["IPC"] = ipc
    m.index.name = "MES"
    with open(CSV, "w", encoding="utf-8", newline="") as f:
        f.write(HEADER)
        m.to_csv(f)
    print(f"IPC {ipc.index.min()} .. {ipc.index.max()} ({len(ipc)} months) written to {CSV}")
