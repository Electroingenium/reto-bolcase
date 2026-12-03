# Bolcase · Cotizacion en un click

Panel en español para analizar ofertas de neumáticos industriales y calcular precios de venta con `pricing_pipeline.cotizar()`. React muestra el panel, el formulario y el historial. FastAPI ejecuta el modelo y PostgreSQL conserva los datos y las cotizaciones.

## Inicio local

Requiere Docker con Compose, Python 3.13 con `uv` y Node.js 22.12 o posterior. Ejecuta estos comandos desde la raíz del proyecto.

```sh
docker compose up -d --wait db
uv sync --locked
npm --prefix frontend ci
npm --prefix frontend run build
uv run uvicorn main:app --host 127.0.0.1 --port 8000
```

Abre [el panel local](http://127.0.0.1:8000). La [documentación de la API](http://127.0.0.1:8000/docs) incluye los esquemas de ambos endpoints.

Para editar el frontend con recarga en directo, mantén FastAPI en el puerto 8000 y ejecuta `npm --prefix frontend run dev` en otra terminal. Vite redirige `/api` a FastAPI.

## Datos y cálculos

- En cada arranque se importan los cuatro libros Excel existentes y `mercado.csv`. El proceso se puede ejecutar por separado con `uv run python -m database`. Volver a importar reemplaza los ejemplos y conserva las cotizaciones guardadas.
- Las ofertas anonimizadas alimentan el modelo y el panel. Las tarifas y las hojas de resultados se guardan en PostgreSQL como datos de referencia. Los indicadores de mercado proceden de `mercado.csv`.
- Los filtros de seis y doce meses toman como referencia la última oferta importada. La tasa de aceptación usa todas las ofertas del período y el margen medio es el promedio de `(PVP − coste) / PVP`.
- Cada cotización utiliza las ofertas anteriores a su fecha de referencia y guarda el resultado completo de `cotizar()`. Si el formulario omite la fecha, se usa la fecha de Madrid.
- La configuración de Compose deja PostgreSQL en `127.0.0.1:55432` con credenciales de desarrollo. Define `DATABASE_URL` antes de iniciar FastAPI para usar otra base PostgreSQL.

La aplicación se sirve en la interfaz local y utiliza la base de datos de desarrollo de Compose.
