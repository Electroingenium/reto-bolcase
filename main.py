import math
from collections import defaultdict
from contextlib import asynccontextmanager
from datetime import datetime
from statistics import mean
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

import psycopg
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field, StringConstraints, field_validator

from database import ROOT, connect, pricing_data, seed
from pricing_pipeline import cotizar, size_key, width_rim
from quote_pdf import render_quote_pdf

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
DIST = ROOT / "frontend" / "dist"


class QuoteInput(BaseModel):
    pcompra: float = Field(ge=0.01, le=1_000_000_000, allow_inf_nan=False)
    medida: Text
    marca: Text
    cliente: Text

    @field_validator("medida")
    @classmethod
    def valid_size(cls, value):
        key = size_key(value)
        if key is None or min(width_rim(key)) <= 0 or not math.isfinite(width_rim(key)[0]):
            raise ValueError("Introduce una medida válida, por ejemplo 26,5-25 EMR09.")
        return value


@asynccontextmanager
async def lifespan(_app):
    seed()
    yield


app = FastAPI(title="Bolcase · Cotización industrial", lifespan=lifespan)


@app.exception_handler(psycopg.OperationalError)
async def database_unavailable(_request: Request, _exc):
    return JSONResponse(status_code=503, content={"detail": "La base de datos no está disponible."})


def acceptance(rows):
    return sum(row["resultado"] == "aceptada" for row in rows) / len(rows) if rows else None


@app.get("/api/dashboard")
def dashboard(periodo: Literal["todo", "6m", "12m"] = "todo"):
    with connect() as db:
        rows = db.execute("""
            SELECT * FROM historical_offers
            WHERE %s = 'todo' OR fecha >= (
                SELECT date_trunc('month', max(fecha)) - make_interval(months => %s) FROM historical_offers
            )
            ORDER BY fecha DESC, id DESC
        """, (periodo, 5 if periodo == "6m" else 11)).fetchall()
        history = rows if periodo == "todo" else db.execute(
            "SELECT * FROM historical_offers ORDER BY fecha DESC, id DESC"
        ).fetchall()
        quotes = db.execute("SELECT * FROM quotes ORDER BY id DESC").fetchall()
        refs = db.execute("""
            SELECT DISTINCT 'marca' AS field, marca AS value FROM historical_offers
            UNION SELECT DISTINCT 'cliente', cliente FROM historical_offers
            UNION SELECT DISTINCT 'medida', medida FROM historical_offers
            ORDER BY field, value
        """).fetchall()
        market = db.execute("""
            SELECT to_char(mes, 'YYYY-MM') AS mes, ipc, caucho
            FROM market_indices WHERE ipc IS NOT NULL OR caucho IS NOT NULL ORDER BY mes
        """).fetchall()

    groups = defaultdict(list)
    for row in rows:
        groups[row["fecha"].strftime("%Y-%m")].append(row)
    months = []
    if groups:
        first, last = sorted(groups)[0], sorted(groups)[-1]
        start_year, start_month = map(int, first.split("-"))
        end_year, end_month = map(int, last.split("-"))
        for month in range(start_year * 12 + start_month - 1, end_year * 12 + end_month):
            year, index = divmod(month, 12)
            key = f"{year:04d}-{index + 1:02d}"
            offers = groups.get(key, [])
            months.append({
                "mes": key,
                "pvp": mean(row["pvp"] for row in offers) if offers else None,
                "coste": mean(row["pcompra"] for row in offers) if offers else None,
                "ofertas": len(offers),
                "aceptacion": acceptance(offers),
            })
    return {
        "kpis": {
            "ofertas": len(rows),
            "aceptacion": acceptance(rows),
            "pvp": mean(row["pvp"] for row in rows) if rows else None,
            "margen": mean((row["pvp"] - row["pcompra"]) / row["pvp"] for row in rows) if rows else None,
        },
        "resultados": {
            status: sum(row["resultado"] == status for row in rows)
            for status in ("aceptada", "rechazada", "perdida_por_alternativa_propia")
        },
        "meses": months,
        "mercado": market,
        "ofertas": rows,
        "historial": history,
        "cotizaciones": quotes,
        "opciones": {key: [ref["value"] for ref in refs if ref["field"] == key]
                     for key in ("marca", "cliente", "medida")},
    }


@app.post("/api/cotizaciones", status_code=201)
def create_quote(payload: QuoteInput):
    fecha = datetime.now(ZoneInfo("Europe/Madrid")).date()
    inputs = payload.model_dump()
    inputs["fecha"] = fecha
    inputs["marca"] = inputs["marca"].upper()
    inputs["cliente"] = inputs["cliente"].upper()
    with connect() as db:
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        hist, market = pricing_data(db, fecha)
        if hist.empty or not hist["RESULTADO"].eq("aceptada").any():
            raise HTTPException(422, "No hay ofertas aceptadas anteriores a esta fecha para calcular la cotización.")
        raw_result = cotizar(**inputs, hist=hist, mercado=market)
        result = {
            key: (float(value) if math.isfinite(value) else None) if isinstance(value, float) else value
            for key, value in raw_result.items()
        }
        return db.execute("""
            INSERT INTO quotes (fecha, medida, marca, cliente, pcompra, result)
            VALUES (%(fecha)s, %(medida)s, %(marca)s, %(cliente)s, %(pcompra)s, %(result)s)
            RETURNING *
        """, {**inputs, "result": Jsonb(result)}).fetchone()


@app.get("/api/cotizaciones/{quote_id}/informe.pdf", response_class=Response,
         responses={200: {"content": {"application/pdf": {}}}})
def download_quote_report(quote_id: int):
    with connect() as db:
        quote = db.execute("SELECT * FROM quotes WHERE id = %s", (quote_id,)).fetchone()
    if quote is None:
        raise HTTPException(404, "No se encontró la cotización.")
    return Response(
        render_quote_pdf(quote), media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="cotizacion-bolcase-{quote_id}.pdf"',
            "Cache-Control": "no-store",
        },
    )


if (DIST / "index.html").is_file():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/", include_in_schema=False)
    def frontend():
        return FileResponse(DIST / "index.html")

    @app.get("/neumatico.png", include_in_schema=False)
    def hero():
        return FileResponse(DIST / "neumatico.png")
