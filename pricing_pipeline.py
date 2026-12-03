"""Pricing pipeline for tyre offers, following the team's architecture diagram:

  [oferta proveedor]            \
  [historico de precios]         \
  [comparacion otros clientes]    >-> Primera estimacion -> Comparacion (IPC, caucho, margenes) -> Segunda estimacion
  [respuesta a ofertas previas] /                                                               |-> Clasificacion de probabilidad
                                                                                                 |-> Calculo de margen
Usage:
    from pricing_pipeline import cotizar
    r = cotizar(pcompra=1600, medida="26,5-25 EMR09", marca="ITR", cliente="CLIENTE 13")
    print(r["informe"])
or  python pricing_pipeline.py   (runs examples and writes pipeline_resultados.xlsx)

Inputs: Información complementaria/OFERTAS_anonimizado.xlsx (offer history),
        tarifas_bolcase.xlsx (scrape_tarifas.py), mercado.csv (IPC + rubber index, filled in by you).
All tunable weights are in CONFIG.
"""
import itertools
import re
from datetime import date
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.neighbors import KNeighborsRegressor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

CONFIG = {
    "ofertas": "Información complementaria/OFERTAS_anonimizado.xlsx",
    "mercado": "mercado.csv",
    "k": 6,                       # neighbours for the history model
    "peso_cliente": 3,            # shrinkage: client history counts n/(n+peso_cliente)
    "peso_otros_clientes": 0.3,   # weight of other clients' price for same size+brand in 1st estimate
    "peso_historico_ipc": 0.3,    # weight of IPC-adjusted past price for same size in 2nd estimate
    "banda_margen": (0.10, 0.90), # 2nd estimate markup kept inside these quantiles of accepted markups
    "peso_caucho_coste": "auto",  # share of supplier cost that follows rubber: "auto" = estimated
                                  # from repeat purchases (see peso_caucho), or a fixed number
    "peso_caucho_defecto": 0.30,  # used by "auto" when there are too few purchase pairs
    "min_pares_caucho": 8,
    "tolerancia_caucho": 0.05,    # warn if supplier cost deviates more than this from the expected cost
    "prob_alta": 0.70, "prob_baja": 0.40,  # thresholds for Alta / Media / Baja
}


# ---------------------------------------------------------------- helpers
def size_key(s):
    """'23,5-25 EMR09' -> '23.5-25'; '35-65-33' / '35/65-33' -> '35/65-33'."""
    m = re.match(r"\s*(\d+(?:[.,]\d+)?)(?:[/-](\d{2}))?-(\d{2})(?!\d)", str(s))
    if not m:
        return None
    w = float(m.group(1).replace(",", "."))
    return f"{w:g}/{m.group(2)}-{m.group(3)}" if m.group(2) else f"{w:g}-{m.group(3)}"


def width_rim(key):
    a, rim = key.rsplit("-", 1)
    w = float(a.split("/")[0])
    return (w / 25.4 if w > 100 else w), int(rim)


def parse_fecha(s):
    m = re.search(r"(\d{2})/(\d{2})/(\d{2,4})", str(s))
    d, mo, y = map(int, m.groups())
    return pd.Timestamp(y + 2000 if y < 100 else y, mo, d)


def resultado(s):
    s = str(s).upper()
    if "SE QUEDA" in s:
        return "perdida_por_alternativa_propia"  # client took another option from the same quote
    return "rechazada" if "RECHA" in s else "aceptada"


# ---------------------------------------------------------------- data
def cargar_ofertas(path=CONFIG["ofertas"]):
    df = pd.read_excel(path).dropna(how="all").reset_index(drop=True)
    df.columns = ["MEDIDA", "MARCA", "PCOMPRA", "PVP", "BENEFICIO", "PCT", "CLIENTE", "FECHA_TXT"]
    df["MARCA"] = df["MARCA"].str.strip()
    df["CLIENTE"] = df["CLIENTE"].str.strip()
    df["FECHA"] = df["FECHA_TXT"].map(parse_fecha)
    df["RESULTADO"] = df["FECHA_TXT"].map(resultado)
    df["KEY"] = df["MEDIDA"].map(size_key)
    df[["ANCHO", "LLANTA"]] = pd.DataFrame(df["KEY"].map(width_rim).tolist())
    df["ES_ITR"] = (df["MARCA"] == "ITR").astype(int)
    df["MARKUP"] = df["PVP"] / df["PCOMPRA"] - 1
    return df


def cargar_mercado(path=CONFIG["mercado"]):
    """Monthly IPC and rubber index. Missing file/values -> that adjustment is skipped."""
    try:
        m = pd.read_csv(path, comment="#")
    except FileNotFoundError:
        return None
    m["MES"] = pd.PeriodIndex(m["MES"], freq="M")
    return m.set_index("MES").sort_index()


def indice(mercado, col, fecha):
    """Index value for the month of `fecha` (last known value if that month is missing)."""
    if mercado is None or col not in mercado or mercado[col].dropna().empty:
        return None
    s = mercado[col].dropna()
    s = s[s.index <= pd.Period(fecha, "M")]
    return float(s.iloc[-1]) if len(s) else None


# ---------------------------------------------------------------- pipeline stages
def primera_estimacion(o, hist):
    """Combines the four inputs of the diagram into a first price."""
    notas = []
    # 1) oferta proveedor + 2) historico de precios: markup learned from similar past offers (KNN)
    X = hist[["ANCHO", "LLANTA", "ES_ITR"]].assign(LOGC=np.log(hist["PCOMPRA"])).values
    knn = make_pipeline(StandardScaler(), KNeighborsRegressor(n_neighbors=min(CONFIG["k"], len(hist))))
    knn.fit(X, np.log1p(hist["MARKUP"]))
    w, r = width_rim(o["KEY"])
    markup = float(np.expm1(knn.predict([[w, r, int(o["MARCA"] == "ITR"), np.log(o["PCOMPRA"])]])[0]))
    notas.append(f"Historico (KNN k={CONFIG['k']}): markup {markup:.1%}")

    # 4) respuesta a ofertas previas de ESTE cliente
    cli = hist[hist["CLIENTE"] == o["CLIENTE"]]
    acc = cli[cli["RESULTADO"] == "aceptada"]
    if len(acc):
        s = len(acc) / (len(acc) + CONFIG["peso_cliente"])
        delta = s * (acc["MARKUP"].median() - hist.loc[hist["RESULTADO"] == "aceptada", "MARKUP"].median())
        markup += delta
        notas.append(f"Cliente acepto {len(acc)} oferta(s): ajuste {delta:+.1%}")
    rej = cli[cli["RESULTADO"] == "rechazada"]
    if len(rej) and markup >= rej["MARKUP"].min():
        markup = rej["MARKUP"].min() - 0.02
        notas.append(f"Cliente rechazo con markup {rej['MARKUP'].min():.1%}: se limita a {markup:.1%}")
    precio = o["PCOMPRA"] * (1 + markup)

    # 3) comparacion con otros clientes: same size and brand, accepted
    otros = hist[(hist["KEY"] == o["KEY"]) & (hist["MARCA"] == o["MARCA"]) &
                 (hist["CLIENTE"] != o["CLIENTE"]) & (hist["RESULTADO"] == "aceptada")]
    if len(otros):
        ref = otros["PVP"].median()
        a = CONFIG["peso_otros_clientes"]
        precio = (1 - a) * precio + a * ref
        notas.append(f"Otros clientes ({len(otros)}) pagaron mediana {ref:,.0f} EUR: peso {a:.0%}")
    else:
        notas.append("Sin precios de otros clientes para esta medida y marca")
    return precio, notas


def modelo(medida):
    return re.sub(r"\s+", " ", str(medida)).strip().upper()


def peso_caucho(hist, mercado):
    """Share of supplier cost that follows the rubber price, estimated from repeat purchases.

    For every pair of purchases of the same model and brand on different dates, compare
    log(cost change) with log(rubber change) and fit a line through the origin:
    log(c1/c0) = s * log(r1/r0). Falls back to CONFIG["peso_caucho_coste"] when there are fewer
    than CONFIG["min_pares_caucho"] pairs or no rubber data. Returns (share, description).
    """
    cfg = CONFIG["peso_caucho_coste"]
    fallback = cfg if isinstance(cfg, (int, float)) else CONFIG["peso_caucho_defecto"]
    if cfg != "auto":
        return fallback, f"{fallback:.0%} (fijo en CONFIG)"
    xs, ys = [], []
    h = hist.assign(MOD=hist["MEDIDA"].map(modelo)).drop_duplicates(["MOD", "MARCA", "FECHA", "PCOMPRA"])
    for _, g in h.groupby(["MOD", "MARCA"]):
        g = g.sort_values("FECHA")
        for (_, a), (_, b) in itertools.combinations(g.iterrows(), 2):
            ra, rb = indice(mercado, "CAUCHO", a["FECHA"]), indice(mercado, "CAUCHO", b["FECHA"])
            if a["FECHA"] != b["FECHA"] and ra and rb and ra != rb:
                xs.append(np.log(rb / ra))
                ys.append(np.log(b["PCOMPRA"] / a["PCOMPRA"]))
    if len(xs) < CONFIG["min_pares_caucho"]:
        return fallback, f"{fallback:.0%} (por defecto: solo {len(xs)} pares de compras)"
    x, y = np.array(xs), np.array(ys)
    s = float(np.clip((x @ y) / (x @ x), 0, 1))
    return s, f"{s:.0%} (estimado con {len(xs)} pares de compras)"


def comparacion(o, precio1, hist, mercado):
    """IPC, rubber price and past margins -> second estimate."""
    notas = []
    hoy = o["FECHA"]
    ipc_hoy = indice(mercado, "IPC", hoy)

    # IPC: bring past accepted prices for this size+brand to today's money
    same = hist[(hist["KEY"] == o["KEY"]) & (hist["MARCA"] == o["MARCA"]) & (hist["RESULTADO"] == "aceptada")]
    precio2 = precio1
    if len(same):
        if ipc_hoy:
            f = [ipc_hoy / (indice(mercado, "IPC", d) or ipc_hoy) for d in same["FECHA"]]
            ref = float(np.median(same["PVP"] * f))
            notas.append(f"IPC: historico de la medida actualizado = {ref:,.0f} EUR")
        else:
            ref = float(same["PVP"].median())
            notas.append("IPC: sin datos en mercado.csv, historico sin actualizar")
        a = CONFIG["peso_historico_ipc"]
        precio2 = (1 - a) * precio1 + a * ref

    # Rubber: is the supplier cost in line with the rubber trend since the last purchase of this tyre?
    # Last purchase of the same model (e.g. "23,5-25 EMR09"), else of the same size and brand.
    caucho_hoy = indice(mercado, "CAUCHO", hoy)
    same_brand = hist[(hist["KEY"] == o["KEY"]) & (hist["MARCA"] == o["MARCA"])]
    same_model = same_brand[same_brand["MEDIDA"].map(modelo) == modelo(o["MEDIDA"])]
    last = (same_model if len(same_model) else same_brand).sort_values("FECHA").tail(1)
    alerta_caucho = None
    if caucho_hoy and len(last):
        c0 = indice(mercado, "CAUCHO", last["FECHA"].iloc[0])
        if c0:
            s, info = peso_caucho(hist, mercado)
            esperado = last["PCOMPRA"].iloc[0] * (1 + s * (caucho_hoy / c0 - 1))
            dif = o["PCOMPRA"] / esperado - 1
            notas.append(f"Caucho {caucho_hoy / c0 - 1:+.1%} desde la ultima compra; peso en coste {info}: "
                         f"coste esperado {esperado:,.0f} EUR, proveedor {dif:+.1%}")
            if abs(dif) > CONFIG["tolerancia_caucho"]:
                alerta_caucho = f"Coste proveedor {dif:+.1%} respecto a la evolucion del caucho: revisar/negociar"
    elif not caucho_hoy:
        notas.append("Caucho: sin datos en mercado.csv")

    # Past margins: keep the markup inside the band of accepted offers for this brand group
    acc = hist[(hist["RESULTADO"] == "aceptada") & (hist["ES_ITR"] == int(o["MARCA"] == "ITR"))]["MARKUP"]
    lo, hi = acc.quantile(CONFIG["banda_margen"][0]), acc.quantile(CONFIG["banda_margen"][1])
    m2 = precio2 / o["PCOMPRA"] - 1
    if m2 < lo or m2 > hi:
        m2 = min(max(m2, lo), hi)
        notas.append(f"Margen limitado a la banda historica [{lo:.1%}, {hi:.1%}]")
        precio2 = o["PCOMPRA"] * (1 + m2)
    return precio2, notas, alerta_caucho


def modelo_probabilidad(hist):
    """P(aceptada | markup, ITR). Offers lost to another option of the same quote are excluded."""
    d = hist[hist["RESULTADO"] != "perdida_por_alternativa_propia"]
    X = np.c_[d["MARKUP"], d["ES_ITR"]]
    yv = (d["RESULTADO"] == "aceptada").astype(int)
    if yv.nunique() < 2:
        return None
    # standardise so the regularisation (C=1, only ~9 rejections) doesn't flatten the markup effect
    return make_pipeline(StandardScaler(), LogisticRegression(C=1.0)).fit(X, yv)


def prob(model, markup, itr):
    return float(model.predict_proba([[markup, int(itr)]])[0, 1]) if model else float("nan")


def clasificar(p):
    if np.isnan(p):
        return "Sin datos"
    return "Alta" if p >= CONFIG["prob_alta"] else ("Baja" if p < CONFIG["prob_baja"] else "Media")


def calculo_margen(o, precio, model, markup_range):
    itr = o["MARCA"] == "ITR"
    margen = precio - o["PCOMPRA"]
    p = prob(model, margen / o["PCOMPRA"], itr)
    # price with highest expected margin = P(win) x margin, scanned only over markups seen in
    # accepted offers (the probability model knows nothing outside that range)
    grid = np.linspace(*markup_range, 101)
    em = [prob(model, m, itr) * o["PCOMPRA"] * m for m in grid]
    mo = grid[int(np.argmax(em))]
    return {"MARGEN_EUR": margen, "MARGEN_PCT_COSTE": margen / o["PCOMPRA"], "MARGEN_PCT_PVP": margen / precio,
            "PROB_ACEPTACION": p, "MARGEN_ESPERADO_EUR": p * margen,
            "PVP_OPTIMO_ESPERADO": o["PCOMPRA"] * (1 + mo), "PROB_EN_OPTIMO": prob(model, mo, itr),
            "MARGEN_ESPERADO_OPTIMO_EUR": max(em)}


# ---------------------------------------------------------------- entry point
def cotizar(pcompra, medida, marca, cliente, fecha=None, hist=None, mercado=None):
    hist = cargar_ofertas() if hist is None else hist
    mercado = cargar_mercado() if mercado is None else mercado
    o = {"PCOMPRA": float(pcompra), "MEDIDA": medida, "KEY": size_key(medida), "MARCA": marca.strip(),
         "CLIENTE": cliente.strip(), "FECHA": pd.Timestamp(fecha or date.today())}
    p1, n1 = primera_estimacion(o, hist)
    p2, n2, alerta = comparacion(o, p1, hist, mercado)
    model = modelo_probabilidad(hist)
    markup_range = tuple(hist.loc[hist["RESULTADO"] == "aceptada", "MARKUP"].quantile([0.05, 0.95]))
    m = calculo_margen(o, p2, model, markup_range)
    clase = clasificar(m["PROB_ACEPTACION"])
    informe = "\n".join(
        [f"{medida} {marca} | {cliente} | coste {pcompra:,.2f} EUR",
         f"1) Primera estimacion: {p1:,.0f} EUR"] + [f"     - {n}" for n in n1] +
        [f"2) Segunda estimacion: {p2:,.0f} EUR"] + [f"     - {n}" for n in n2] +
        ([f"   ! {alerta}"] if alerta else []) +
        [f"3) Probabilidad de aceptacion: {m['PROB_ACEPTACION']:.0%} ({clase})",
         f"4) Margen: {m['MARGEN_EUR']:,.0f} EUR ({m['MARGEN_PCT_COSTE']:.1%} s/coste, "
         f"{m['MARGEN_PCT_PVP']:.1%} s/PVP), esperado {m['MARGEN_ESPERADO_EUR']:,.0f} EUR",
         f"   Precio con mayor margen esperado: {m['PVP_OPTIMO_ESPERADO']:,.0f} EUR "
         f"(prob. {m['PROB_EN_OPTIMO']:.0%}, margen esperado {m['MARGEN_ESPERADO_OPTIMO_EUR']:,.0f} EUR)"])
    return {"PRIMERA_ESTIMACION": p1, "SEGUNDA_ESTIMACION": p2, "CLASE_PROBABILIDAD": clase,
            "ALERTA_CAUCHO": alerta, **m, "informe": informe}


def backtest(hist, mercado):
    """Re-quote every past offer using only the offers dated BEFORE it (no look-ahead)."""
    rows = []
    for _, r in hist.sort_values("FECHA").iterrows():
        prev = hist[hist["FECHA"] < r["FECHA"]]
        if len(prev) < 10:  # need some history to quote from
            continue
        q = cotizar(r["PCOMPRA"], r["MEDIDA"], r["MARCA"], r["CLIENTE"], r["FECHA"], prev, mercado)
        rows.append({"FECHA": r["FECHA"].date(), "MEDIDA": r["MEDIDA"], "MARCA": r["MARCA"],
                     "CLIENTE": r["CLIENTE"], "PCOMPRA": r["PCOMPRA"], "PVP_REAL": r["PVP"],
                     "RESULTADO_REAL": r["RESULTADO"],
                     **{k: (round(v, 3) if isinstance(v, float) else v) for k, v in q.items() if k != "informe"}})
    return pd.DataFrame(rows)


if __name__ == "__main__":
    hist, mercado = cargar_ofertas(), cargar_mercado()
    for args in [(1600, "26,5-25 EMR09", "ITR", "CLIENTE 13"),
                 (2035.22, "29,5-25 EMR09", "ITR", "CLIENTE 01"),
                 (1100, "23,5-25 AL36", "AEOLUX", "CLIENTE NUEVO")]:
        print(cotizar(*args, hist=hist, mercado=mercado)["informe"], "\n")
    bt = backtest(hist, mercado)
    err = (bt["SEGUNDA_ESTIMACION"] / bt["PVP_REAL"] - 1).abs()
    print(f"Backtest on {len(bt)} offers (only earlier offers used): mean |2nd estimate - real PVP| = {err.mean():.1%}")
    print(bt.groupby("RESULTADO_REAL")[["PROB_ACEPTACION"]].mean().round(2).to_string())
    bt.to_excel("pipeline_resultados.xlsx", index=False)
