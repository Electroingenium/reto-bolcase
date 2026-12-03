# Bolcase · Cotizacion en un click

Panel en español para analizar ofertas de neumáticos industriales y calcular precios de venta con `pricing_pipeline.cotizar()`. React muestra el panel, el formulario y el historial. FastAPI ejecuta el modelo y PostgreSQL conserva los datos y las cotizaciones.

## Inicio local

Requiere Docker con Compose. Ejecuta este comando desde la raíz del proyecto.

```sh
docker compose up --build -d --wait
```

Abre [el panel local](http://127.0.0.1:8000). La [documentación de la API](http://127.0.0.1:8000/docs) incluye los datos de las rutas y la descarga de informes en PDF.

Compose ejecuta tres servicios. `frontend` compila React y lo sirve con Nginx, que reenvía `/api` y la documentación a `backend`. `backend` ejecuta FastAPI y se conecta a PostgreSQL en `db`. El comando `docker compose down` detiene los servicios y conserva el volumen `bolcase_data`.

Para ver los registros, ejecuta `docker compose logs -f`. Si ya hay otro servidor local en el puerto 8000, detenlo antes de levantar el servicio `frontend`.

## Datos y cálculos

- PostgreSQL almacena el histórico de ofertas, los indicadores de mercado y las cotizaciones. El catálogo del formulario se obtiene de las marcas, medidas y clientes del histórico.
- Al crear un volumen nuevo, PostgreSQL aplica el esquema y carga los datos iniciales de `db/`. El volumen existente conserva sus tablas y sus datos al reiniciar o actualizar Compose. Si usas una base externa vacía, ejecuta `db/01-schema.sql` y `db/02-initial-data.sql` con `psql` en ese orden.
- Los filtros de seis y doce meses toman como referencia la última oferta importada. La tasa de aceptación usa todas las ofertas del período y el margen medio es el promedio de `(PVP − coste) / PVP`.
- El servidor usa la fecha actual de Madrid para cada cotización, consulta las ofertas anteriores a ese día y guarda el resultado completo de `cotizar()`.
- La configuración de Compose permite conectar herramientas locales a PostgreSQL en `127.0.0.1:55432` con las credenciales de desarrollo de `compose.yaml`.

## Catálogo de la demo estática

GitHub Pages usa una copia del catálogo en `frontend/src/demo-catalog.json`. Para actualizarla desde una base con clientes anonimizados, ejecuta `uv run python -m database export-demo-catalog --output frontend/src/demo-catalog.json` desde la raíz. El comando usa `DATABASE_URL` si está definida. Las ofertas y las cotizaciones de la demo se simulan en el navegador.
