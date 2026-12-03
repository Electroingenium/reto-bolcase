"""KNN regression to estimate the sale price (PVP) of tyre offers.

Features: purchase cost, tyre width & rim (parsed from MEDIDA Y MODELO), brand is ITR, and
TARIFA_REF = Bolcase's median retread list price for the same size (from tarifas_bolcase.xlsx,
produced by scrape_tarifas.py). BENEFICIO and % are excluded (computed from PVP -> leakage).

The model predicts the markup PVP/PCOMPRA (KNN can't extrapolate raw prices), evaluated with
leave-one-out CV. Each price is also checked against the tariff (see check_pvp).
Writes knn_pvp_resultados.xlsx.
"""
import re
import numpy as np
import pandas as pd
from sklearn.neighbors import KNeighborsRegressor
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
from sklearn.model_selection import LeaveOneOut, cross_val_predict

SRC = "Información complementaria/OFERTAS_anonimizado.xlsx"
TARIFAS = "tarifas_bolcase.xlsx"
RETREAD_SECTIONS = ["Molde Industrial", "Autoclave industrial pequeña", "Autoclave industrial grande"]


# ---------- tyre size parsing ----------
def size_key(s):
    """'23,5-25 EMR09' -> (23.5, None, 25); '35-65-33' / '35/65-33' -> (35.0, 65, 33)."""
    m = re.match(r"\s*(\d+(?:[.,]\d+)?)(?:[/-](\d{2}))?-(\d{2})(?!\d)", str(s))
    if not m:
        return None
    width = float(m.group(1).replace(",", "."))
    return (width, int(m.group(2)) if m.group(2) else None, int(m.group(3)))


def width_rim(key):
    w, _, rim = key
    return (w / 25.4 if w > 100 else w), rim  # metric widths (750/65) to inches


# ---------- tariff reference ----------
tar = pd.read_excel(TARIFAS)
tar = tar[tar["SECCION"].isin(RETREAD_SECTIONS)].copy()
tar["KEY"] = tar["MEDIDA"].map(size_key)
tar = tar.dropna(subset=["KEY"])
tar_ref = tar.groupby("KEY")["PRECIO"].median()  # one retread price per size
tar_wr = np.array([width_rim(k) for k in tar_ref.index])


def tarifa_ref(key):
    """Retread list price for this size; if the size isn't listed, use the nearest listed size."""
    if key in tar_ref.index:
        return tar_ref[key], True
    w, r = width_rim(key)
    i = np.argmin(((tar_wr[:, 0] - w) / 10) ** 2 + ((tar_wr[:, 1] - r) / 10) ** 2)
    return tar_ref.iloc[i], False


# ---------- offers ----------
df = pd.read_excel(SRC).dropna(how="all").reset_index(drop=True)
df.columns = ["MEDIDA", "MARCA", "PCOMPRA", "PVP", "BENEFICIO", "PCT", "CLIENTE", "FECHA"]
df["KEY"] = df["MEDIDA"].map(size_key)
df[["ANCHO", "LLANTA"]] = pd.DataFrame(df["KEY"].map(width_rim).tolist())
df[["TARIFA_REF", "TARIFA_EXACTA"]] = pd.DataFrame(df["KEY"].map(tarifa_ref).tolist())
df["ES_ITR"] = (df["MARCA"].str.strip() == "ITR").astype(int)
df["LOG_PCOMPRA"] = np.log(df["PCOMPRA"])
df["LOG_TARIFA"] = np.log(df["TARIFA_REF"])
df["COSTE_VS_TARIFA"] = np.log(df["PCOMPRA"] / df["TARIFA_REF"])

y = np.log(df["PVP"] / df["PCOMPRA"]).values  # log markup
FEATURE_SETS = {
    "sin tarifa": ["LOG_PCOMPRA", "ANCHO", "LLANTA", "ES_ITR"],
    "con tarifa": ["LOG_PCOMPRA", "ANCHO", "LLANTA", "ES_ITR", "LOG_TARIFA"],
    "coste vs tarifa": ["LOG_PCOMPRA", "ES_ITR", "COSTE_VS_TARIFA"],
}


def model(k, w):
    return make_pipeline(StandardScaler(), KNeighborsRegressor(n_neighbors=k, weights=w))


def loo_pvp(feats, k, w):
    return np.exp(cross_val_predict(model(k, w), df[feats].values, y, cv=LeaveOneOut())) * df["PCOMPRA"].values


rows = []
for name, feats in FEATURE_SETS.items():
    for w in ["uniform", "distance"]:
        for k in range(1, 11):
            p = loo_pvp(feats, k, w)
            rows.append({"features": name, "k": k, "weights": w,
                         "MAE_EUR": np.mean(np.abs(p - df["PVP"])),
                         "MAPE_%": 100 * np.mean(np.abs(p - df["PVP"]) / df["PVP"])})
grid = pd.DataFrame(rows).sort_values("MAPE_%")
print("Best per feature set (leave-one-out):")
print(grid.groupby("features").first().sort_values("MAPE_%").to_string())
base = df["PCOMPRA"] * np.median(df["PVP"] / df["PCOMPRA"])
print(f"Baseline cost x median markup: MAPE {100*np.mean(np.abs(base-df['PVP'])/df['PVP']):.2f}%")

best = grid.iloc[0]
FEATS, K, W = FEATURE_SETS[best.features], int(best.k), best.weights
print(f"\nChosen: {best.features}, k={K}, {W}")
pred = loo_pvp(FEATS, K, W)

# ---------- sanity check against the tariff ----------
ratio = df["PVP"] / df["TARIFA_REF"]  # historic PVP relative to retread list price
R_LO, R_HI = ratio.quantile(0.05), ratio.quantile(0.95)


def check_pvp(pvp, pcompra, tarifa):
    flags = []
    if pvp <= pcompra:
        flags.append("PVP <= coste")
    # Note: "new tyre below retread list price" is NOT flagged: it holds for ~85% of real offers,
    # the web tariff is a list price well above what new tyres are actually sold for.
    r = pvp / tarifa
    if r < R_LO or r > R_HI:
        flags.append(f"PVP/tarifa {r:.2f} fuera del rango historico [{R_LO:.2f}-{R_HI:.2f}]")
    return "; ".join(flags) or "OK"


out = df[["MEDIDA", "MARCA", "CLIENTE", "FECHA", "PCOMPRA", "PVP", "TARIFA_REF", "TARIFA_EXACTA"]].copy()
out["PVP_KNN_LOO"] = pred.round(2)
out["ERROR_EUR"] = (out["PVP_KNN_LOO"] - out["PVP"]).round(2)
out["ERROR_%"] = (100 * out["ERROR_EUR"] / out["PVP"]).round(1)
out["PVP_REAL_VS_TARIFA"] = ratio.round(3)
out["CHECK_PVP_REAL"] = [check_pvp(*a) for a in zip(df["PVP"], df["PCOMPRA"], df["TARIFA_REF"])]
out["CHECK_PVP_KNN"] = [check_pvp(*a) for a in zip(pred, df["PCOMPRA"], df["TARIFA_REF"])]
print(f"\nTariff checks on real offers: {(out['CHECK_PVP_REAL'] != 'OK').sum()} flagged; "
      f"on KNN predictions: {(out['CHECK_PVP_KNN'] != 'OK').sum()} flagged")
print(out.loc[out["CHECK_PVP_REAL"] != "OK", ["MEDIDA", "MARCA", "PVP", "TARIFA_REF", "CHECK_PVP_REAL"]].to_string())

with pd.ExcelWriter("knn_pvp_resultados.xlsx") as xw:
    out.to_excel(xw, sheet_name="Predicciones", index=False)
    grid.to_excel(xw, sheet_name="Busqueda_k", index=False)
    tar_ref.rename("TARIFA_REF").reset_index().assign(
        KEY=lambda d: d["KEY"].astype(str)).to_excel(xw, sheet_name="Tarifa_por_medida", index=False)

# ---------- final model for new offers ----------
final = model(K, W).fit(df[FEATS].values, y)


def predict_pvp(pcompra, medida, itr=True):
    """Suggested PVP for a new offer, plus the tariff check result."""
    key = size_key(medida)
    w, r = width_rim(key)
    t, _ = tarifa_ref(key)
    vals = {"LOG_PCOMPRA": np.log(pcompra), "ANCHO": w, "LLANTA": r, "ES_ITR": int(itr),
            "LOG_TARIFA": np.log(t), "COSTE_VS_TARIFA": np.log(pcompra / t)}
    pvp = float(np.exp(final.predict([[vals[f] for f in FEATS]])[0]) * pcompra)
    return pvp, check_pvp(pvp, pcompra, t)


if __name__ == "__main__":
    pvp, chk = predict_pvp(1600, "26,5-25")
    print(f"\nExample: 26,5-25 ITR at 1600 EUR cost -> PVP ~ {pvp:.0f} EUR [{chk}]")
