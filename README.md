# Reto Bolcase

## Backend: API de entrada de datos

Base de datos SQLite y API (FastAPI) en la que N8N registra lo que entra por correo,
WhatsApp y llamadas: mensajes en bruto, solicitudes de oferta, ofertas, respuestas de los
clientes y precios negociados con el proveedor.

```powershell
uv sync                                         # Python 3.13 y dependencias
uv run python -m backend.historico              # carga OFERTAS_anonimizado.xlsx en la base
uv run uvicorn backend.api:app --reload         # http://localhost:8000/docs
uv run pytest                                   # tests
```

- Base de datos: `data/bolcase.db` (cambiar con la variable `BOLCASE_DB`).
- Seguridad: con la variable `BOLCASE_API_KEY` definida, cada petición debe llevar la cabecera
  `X-API-Key`.

| Método y ruta | Uso |
|---|---|
| `POST /entrada/mensaje` | Correo, WhatsApp o llamada tal cual llega; no duplica si N8N reintenta (`id_externo`) e identifica al remitente |
| `GET /entrada/mensajes?estado=pendiente` | Mensajes por procesar |
| `POST /contactos`, `GET /contactos/resolver` | Directorio de clientes y proveedores (correo y teléfono) |
| `POST /solicitudes` | Petición de oferta de un cliente, con sus líneas |
| `POST /ofertas` | Oferta generada (varias alternativas comparten `id_oferta`) |
| `POST /ofertas/{id}/respuesta` | Respuesta del cliente; al aceptar una alternativa, las demás de la misma medida quedan como `perdida_por_alternativa_propia` |
| `POST /precios-proveedor`, `GET /precios-proveedor/ultimo` | Precio negociado con el proveedor y último precio vigente |
| `POST /llamadas` | Resumen estructurado de una llamada |
| `POST /historico/importar` | Recarga el Excel histórico (no toca lo registrado por la API) |
