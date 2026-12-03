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
| `POST /entrada/mensajes/{id}/procesar` | El LLM local extrae los datos y los registra (solicitud, respuesta o precio de proveedor); lo dudoso queda en estado `revision` |
| `POST /entrada/procesar-pendientes` | Procesa los pendientes (para un N8N programado) |
| `POST /entrada/mensaje` | Correo, WhatsApp o llamada tal cual llega; no duplica si N8N reintenta (`id_externo`) e identifica al remitente |
| `GET /entrada/mensajes?estado=pendiente` | Mensajes por procesar |
| `POST /contactos`, `GET /contactos/resolver` | Directorio de clientes y proveedores (correo y teléfono) |
| `POST /solicitudes` | Petición de oferta de un cliente, con sus líneas |
| `POST /ofertas` | Oferta generada (varias alternativas comparten `id_oferta`) |
| `POST /ofertas/{id}/respuesta` | Respuesta del cliente; al aceptar una alternativa, las demás de la misma medida quedan como `perdida_por_alternativa_propia` |
| `POST /precios-proveedor`, `GET /precios-proveedor/ultimo` | Precio negociado con el proveedor y último precio vigente |
| `POST /llamadas` | Resumen estructurado de una llamada |
| `POST /historico/importar` | Recarga el Excel histórico (no toca lo registrado por la API) |

### LLM local (Ollama)

La extracción usa **Qwen 3.5 9B** en local con Ollama: los mensajes no salen de la empresa.

```powershell
winget install Ollama.Ollama          # arranca el servidor en http://localhost:11434
ollama pull qwen3.5:9b                # 6,6 GB; cabe en una GPU de 8 GB
uv run python -m backend.evaluacion   # mide aciertos y tiempo con tests/data/mensajes_evaluacion.json
```

- Variables: `OLLAMA_URL`, `OLLAMA_MODELO` (por defecto `qwen3.5:9b`) y `OLLAMA_KEEP_ALIVE`
  (`30m`: cargar el modelo en frío tarda 1-2 minutos).
- El modelo devuelve JSON con un esquema fijo (todos los campos obligatorios) que se valida con
  Pydantic. Una comprobación sin IA descarta medidas que no estén escritas en el mensaje.
- Resultado en una RTX 4060 (8 GB): 18/18 mensajes del juego de ajuste y 10/10 del de control
  (redactado aparte), unos 12 s por mensaje.
