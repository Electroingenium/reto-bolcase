"""Mide cuánto acierta el LLM local con un juego de mensajes de prueba.

    uv run python -m backend.evaluacion                 # modelo de OLLAMA_MODELO
    uv run python -m backend.evaluacion qwen3.5:9b      # otro modelo

Dos conjuntos: «mensajes» (el de ajuste) y «mensajes_control» (redactados aparte y nunca
usados para escribir el prompt: es la medida honesta).

Para cada mensaje compara: tipo, medidas, cantidades, precios, resultado, precio de la
competencia y validez. Escribe el detalle en data/evaluacion_<modelo>.json.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from pathlib import Path

from pricing_pipeline import size_key

from . import db, esquemas, extraccion, servicios

DATOS = Path(__file__).resolve().parent.parent / "tests" / "data" / "mensajes_evaluacion.json"


def prepara_base(ruta: Path, juego: dict) -> None:
    db.inicializa(ruta)
    with db.conexion(ruta) as con:
        for c in juego["contactos"]:
            servicios.guarda_contacto(con, esquemas.Contacto(**c))
        for o in juego["ofertas_pendientes"]:
            servicios.registra_oferta(con, esquemas.Oferta(**o))


def compara(esperado: dict, x: extraccion.Extraccion) -> dict:
    """Devuelve {campo: acierto} solo para los campos que el mensaje define."""
    res = {}
    tipos = esperado["tipo"] if isinstance(esperado["tipo"], list) else [esperado["tipo"]]
    res["tipo"] = x.tipo in tipos
    if "medidas" in esperado:
        res["medidas"] = ({size_key(m) for m in esperado["medidas"]}
                          == {size_key(ln.medida) for ln in x.lineas})
    if "cantidades" in esperado:
        res["cantidades"] = sorted(esperado["cantidades"]) == sorted(
            ln.cantidad for ln in x.lineas if ln.cantidad is not None)
    if "precios" in esperado:
        res["precios"] = sorted(esperado["precios"]) == sorted(
            ln.precio for ln in x.lineas if ln.precio is not None)
    if "resultado" in esperado:
        res["resultado"] = x.resultado == esperado["resultado"]
    if "precio_competencia" in esperado:
        res["precio_competencia"] = x.precio_competencia == esperado["precio_competencia"]
    if "valido_hasta" in esperado:
        res["valido_hasta"] = str(x.valido_hasta) == esperado["valido_hasta"]
    return res


def evalua(modelo: str | None = None, conjunto: str = "mensajes") -> dict:
    if modelo:
        os.environ["OLLAMA_MODELO"] = modelo
    juego = json.loads(DATOS.read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        ruta = Path(tmp) / "eval.db"
        prepara_base(ruta, juego)
        filas = []
        with db.conexion(ruta) as con:
            # Calentamiento: la primera llamada carga el modelo en la GPU
            extraccion.extrae("hola", "whatsapp", "x", {}, timeout=600)
            for i, m in enumerate(juego[conjunto], 1):
                quien = servicios.resuelve_remitente(con, m["remitente"])
                ctx = extraccion.contexto_mensaje(con, m["remitente"], quien["cliente"],
                                                  quien["proveedor"])
                t0 = time.perf_counter()
                try:
                    x = extraccion.extrae(m["texto"], m["canal"], m["remitente"], ctx)
                    aciertos, error = compara(m["esperado"], x), None
                    salida = x.model_dump(mode="json")
                except extraccion.ErrorExtraccion as err:
                    aciertos, error, salida = {"tipo": False}, str(err), None
                seg = time.perf_counter() - t0
                filas.append({"n": i, "texto": m["texto"][:70], "esperado": m["esperado"],
                              "salida": salida, "aciertos": aciertos, "error": error,
                              "segundos": round(seg, 2)})
                marca = "✓" if all(aciertos.values()) else "✗"
                fallos = [k for k, v in aciertos.items() if not v]
                print(f"{marca} {i:2d} {seg:5.1f}s  {m['texto'][:60]!r}"
                      + (f"  FALLA: {', '.join(fallos)}" if fallos else ""))
    campos: dict[str, list[bool]] = {}
    for f in filas:
        for k, v in f["aciertos"].items():
            campos.setdefault(k, []).append(v)
    resumen = {
        "modelo": extraccion.modelo_activo(),
        "conjunto": conjunto,
        "mensajes": len(filas),
        "mensajes_correctos": sum(all(f["aciertos"].values()) for f in filas),
        "por_campo": {k: f"{sum(v)}/{len(v)}" for k, v in campos.items()},
        "segundos_medios": round(sum(f["segundos"] for f in filas) / len(filas), 2),
    }
    salida = DATOS.parent.parent.parent / "data" / \
        f"evaluacion_{resumen['modelo'].replace(':', '_')}_{conjunto}.json"
    salida.parent.mkdir(exist_ok=True)
    salida.write_text(json.dumps({"resumen": resumen, "detalle": filas}, ensure_ascii=False,
                                 indent=1), encoding="utf-8")
    return resumen


if __name__ == "__main__":
    modelo = sys.argv[1] if len(sys.argv) > 1 else None
    for conjunto in ("mensajes", "mensajes_control"):
        print(f"== {conjunto} ==")
        print(json.dumps(evalua(modelo, conjunto), ensure_ascii=False, indent=1))
