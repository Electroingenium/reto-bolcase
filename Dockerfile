FROM python:3.13-slim-bookworm

COPY --from=ghcr.io/astral-sh/uv:0.11.26 /uv /usr/local/bin/uv

ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1

WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project --no-cache

COPY main.py database.py pricing_pipeline.py quote_pdf.py ./
COPY mercado.csv tarifas_bolcase.xlsx pipeline_resultados.xlsx knn_pvp_resultados.xlsx ./
COPY ["Información complementaria/OFERTAS_anonimizado.xlsx", "Información complementaria/"]
COPY assets/bolcase-logo.png assets/bolcase-logo.png

USER 10001:10001
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
