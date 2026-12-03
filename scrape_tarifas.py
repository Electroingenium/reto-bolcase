"""Scrape the Bolcase price list (https://bolcase.com/es/tarifas/) into tarifas_bolcase.xlsx.

Sections on the page:
  - Molde Industrial / Autoclave industrial pequeña / grande: retread price per size and tread pattern
  - Precio venta de carcasas: casing sale price per size
  - Neumático nuevo: new tyre price per brand (the page's "Medida" there is just a number, e.g. "19",
    not a full tyre size, so those rows cannot be matched to an offer by size)
One output row per (section, size, pattern/brand) with a price.
"""
import requests
import pandas as pd
from bs4 import BeautifulSoup

URL = "https://bolcase.com/es/tarifas/"


def to_num(s):
    s = s.strip()
    if not s:
        return None
    try:
        return float(s.replace(".", "").replace(",", ".")) if "," in s else float(s)
    except ValueError:
        return None


def scrape(url=URL):
    r = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=30)
    r.raise_for_status()
    soup = BeautifulSoup(r.content, "html.parser")
    rows = []
    for section in soup.select("ul.rates > li"):
        title = section.find("b")
        uso = title.find("span")
        uso_txt = uso.get_text(strip=True) if uso else ""
        if uso:
            uso.extract()
        seccion = title.get_text(strip=True)
        # each tyre entry is an <li> whose direct children are <dl> cells
        for item in section.find_all("li"):
            dls = item.find_all("dl", recursive=False)
            if not dls:
                continue
            cells = {dl.dt.get_text(strip=True): dl.dd.get_text(strip=True) for dl in dls}
            medida = cells.pop("Medida", "").rstrip('"').strip()
            marca = cells.pop("Marca", "")
            for label, value in cells.items():
                price = to_num(value)
                if label and price is not None:
                    rows.append({"SECCION": seccion, "USO": uso_txt, "MEDIDA": medida,
                                 "DIBUJO": "" if label == "Precio venta" else label,
                                 "MARCA": marca, "PRECIO": price})
    return pd.DataFrame(rows)


if __name__ == "__main__":
    df = scrape()
    df.to_excel("tarifas_bolcase.xlsx", index=False)
    print(df.shape)
    print(df.groupby("SECCION")["PRECIO"].describe()[["count", "min", "max"]])
