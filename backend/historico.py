"""Carga inicial: ofertas del Excel histórico y precios de compra como precios negociados.

    python -m backend.historico            # usa CONFIG["ofertas"] de pricing_pipeline
"""

from __future__ import annotations

import re
import sys

from pricing_pipeline import CONFIG, cargar_ofertas

from . import db

_RE_MEDIDA = re.compile(r"^\s*\d+(?:[.,]\d+)?(?:\s*[/-]\s*\d+(?:[.,]\d+)?)+\s*")


def _separa(medida_txt: str) -> tuple[str, str | None]:
    """'29,5-25 EMR09' -> ('29,5-25', 'EMR09'); '17,5-25VKT' -> ('17,5-25', 'VKT')."""
    t = str(medida_txt).strip()
    m = _RE_MEDIDA.match(t)
    if not m:
        return t, None
    resto = re.sub(r"\s+", " ", t[m.end():]).strip().upper()
    return m.group(0).strip(), resto or None


def carga(ruta_excel: str = CONFIG["ofertas"], ruta_db=None) -> dict:
    """Sustituye lo importado antes (origen 'historico'); lo registrado por la API se conserva."""
    df = cargar_ofertas(ruta_excel)
    db.inicializa(ruta_db)
    with db.conexion(ruta_db) as con:
        con.execute("DELETE FROM ofertas WHERE origen='historico'")
        con.execute("DELETE FROM precios_proveedor WHERE origen='historico'")
        n_of = n_pr = 0
        vistos = set()
        for r in df.itertuples():
            medida, modelo = _separa(r.MEDIDA)
            m = re.fullmatch(r"CLIENTE\s+(\d+)", r.CLIENTE)
            cod = f"C{m.group(1)}" if m else re.sub(r"[^A-Z0-9]", "", r.CLIENTE.upper())[:10]
            fecha = r.FECHA.date().isoformat()
            con.execute(
                "INSERT INTO ofertas (id_oferta, cliente, medida, medida_key, modelo, marca, "
                "pcompra, pvp, fecha, resultado, origen, texto_original) "
                "VALUES (?,?,?,?,?,?,?,?,?,?, 'historico', ?)",
                (f"{cod}-{r.FECHA:%Y%m%d}", r.CLIENTE, medida, r.KEY, modelo, r.MARCA.upper(),
                 float(r.PCOMPRA), float(r.PVP), fecha, r.RESULTADO, r.FECHA_TXT))
            n_of += 1
            clave = (r.KEY, modelo, r.MARCA.upper(), fecha, float(r.PCOMPRA))
            if clave not in vistos:
                vistos.add(clave)
                con.execute(
                    "INSERT INTO precios_proveedor (medida, medida_key, modelo, marca, precio, "
                    "fecha, origen) VALUES (?,?,?,?,?,?, 'historico')",
                    (medida, r.KEY, modelo, r.MARCA.upper(), float(r.PCOMPRA), fecha))
                n_pr += 1
    return {"ofertas": n_of, "precios_proveedor": n_pr}


if __name__ == "__main__":
    print(carga(*sys.argv[1:2]))
