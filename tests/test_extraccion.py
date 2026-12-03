"""Procesado de mensajes con un LLM simulado (el real se mide con backend.evaluacion)."""

import os

import pytest

from backend import extraccion
from backend.extraccion import Extraccion, LineaExtraida


@pytest.fixture
def llm_simulado(monkeypatch):
    """Sustituye la llamada a Ollama por respuestas fijas por palabra clave del texto."""
    respuestas: dict[str, Extraccion] = {}

    def falso(texto, canal, remitente, contexto):
        for clave, x in respuestas.items():
            if clave in texto:
                falso.contextos.append(contexto)
                return x
        raise extraccion.ErrorExtraccion("Ollama no disponible")

    falso.contextos = []
    monkeypatch.setattr(extraccion, "extrae", falso)
    return respuestas, falso


def _mensaje(c, texto, remitente="600000113", canal="whatsapp"):
    return c.post("/entrada/mensaje", json={"canal": canal, "remitente": remitente,
                                            "texto": texto}).json()["id"]


def _contactos(c):
    c.post("/contactos", json={"tipo": "cliente", "codigo": "CLIENTE 13",
                               "telefono": "600000113"})
    c.post("/contactos", json={"tipo": "proveedor", "codigo": "PROVEEDOR ITR",
                               "email": "ventas@proveedor-itr.example"})


def test_solicitud(cliente_api, llm_simulado):
    resp, _ = llm_simulado
    _contactos(cliente_api)
    resp["precio de 2"] = Extraccion(tipo="nueva_solicitud", resumen="Pide 29,5-25", lineas=[
        LineaExtraida(medida="29,5-25", modelo="EMR09", cantidad=2)])
    mid = _mensaje(cliente_api, "Me pasas precio de 2 ruedas 29,5-25?")
    r = cliente_api.post(f"/entrada/mensajes/{mid}/procesar").json()
    assert r["estado"] == "procesado" and r["cliente"] == "CLIENTE 13"
    sid = r["acciones"][0]["id"]
    s = cliente_api.get(f"/solicitudes/{sid}").json()
    assert s["cliente"] == "CLIENTE 13" and s["lineas"][0]["cantidad"] == 2


def test_solicitud_remitente_desconocido_va_a_revision(cliente_api, llm_simulado):
    resp, _ = llm_simulado
    resp["precio"] = Extraccion(tipo="nueva_solicitud", resumen="Pide precio",
                                lineas=[LineaExtraida(medida="26,5-25")])
    mid = _mensaje(cliente_api, "Me das precio de 26,5-25?", remitente="699999999")
    r = cliente_api.post(f"/entrada/mensajes/{mid}/procesar").json()
    assert r["estado"] == "revision" and "no identificado" in r["revision"]
    assert cliente_api.get("/entrada/mensajes", params={"estado": "revision"}).json()


def test_respuesta_enlaza_oferta_pendiente(cliente_api, llm_simulado):
    resp, falso = llm_simulado
    _contactos(cliente_api)
    of = cliente_api.post("/ofertas", json={"cliente": "CLIENTE 13", "lineas": [
        {"medida": "29,5-25", "modelo": "EMR09", "marca": "ITR", "pcompra": 2035, "pvp": 2510}]}
    ).json()
    resp["caro"] = Extraccion(tipo="respuesta_oferta", resultado="contraoferta",
                              motivo="precio", precio_competencia=2300, resumen="Caro",
                              lineas=[LineaExtraida(medida="29,5-25")])
    mid = _mensaje(cliente_api, "Nos sale caro, tenemos otra a 2.300")
    r = cliente_api.post(f"/entrada/mensajes/{mid}/procesar").json()
    assert r["estado"] == "procesado"
    assert r["acciones"][0]["id_oferta"] == of["id_oferta"]
    # El LLM recibió las ofertas pendientes del cliente como contexto
    assert falso.contextos[-1]["ofertas_pendientes"][0]["id_oferta"] == of["id_oferta"]
    ln = cliente_api.get(f"/ofertas/{of['id_oferta']}").json()[0]
    assert ln["resultado"] == "contraoferta" and ln["precio_competencia"] == 2300


def test_respuesta_ambigua_va_a_revision(cliente_api, llm_simulado):
    resp, _ = llm_simulado
    _contactos(cliente_api)
    for medida in ("29,5-25", "26,5-25"):
        cliente_api.post("/ofertas", json={"cliente": "CLIENTE 13", "fecha": "2026-12-01",
                                           "lineas": [{"medida": medida, "marca": "ITR",
                                                       "pcompra": 1000, "pvp": 1300}]})
    resp["adelante"] = Extraccion(tipo="respuesta_oferta", resultado="aceptada", resumen="Ok")
    mid = _mensaje(cliente_api, "Ok adelante")
    r = cliente_api.post(f"/entrada/mensajes/{mid}/procesar").json()
    assert r["estado"] == "revision" and "oferta" in r["revision"]
    assert all(o["resultado"] == "pendiente" for o in cliente_api.get("/ofertas").json())


def test_precio_proveedor(cliente_api, llm_simulado):
    resp, _ = llm_simulado
    _contactos(cliente_api)
    resp["2.010"] = Extraccion(tipo="precio_proveedor", proveedor="otro nombre",
                               valido_hasta="2099-12-15", resumen="Precio",
                               lineas=[LineaExtraida(medida="29,5-25", modelo="EMR09",
                                                     marca="ITR", precio=2010)])
    mid = _mensaje(cliente_api, "Os confirmo 2.010 €/ud", remitente="ventas@proveedor-itr.example",
                   canal="correo")
    r = cliente_api.post(f"/entrada/mensajes/{mid}/procesar").json()
    assert r["estado"] == "procesado" and r["proveedor"] == "PROVEEDOR ITR"  # manda el directorio
    u = cliente_api.get("/precios-proveedor/ultimo",
                        params={"medida": "29,5-25", "marca": "ITR", "modelo": "EMR09"}).json()
    assert u["precio"] == 2010 and u["origen"] == "correo" and u["valido_hasta"] == "2099-12-15"


def test_otro_se_descarta_y_error_se_guarda(cliente_api, llm_simulado):
    resp, _ = llm_simulado
    resp["Gracias"] = Extraccion(tipo="otro", resumen="Cortesía")
    a = _mensaje(cliente_api, "Gracias! Buena semana")
    b = _mensaje(cliente_api, "texto que el LLM no sabe leer")
    r = cliente_api.post("/entrada/procesar-pendientes").json()
    estados = {x["mensaje_id"]: x["estado"] for x in r}
    assert estados == {a: "descartado", b: "error"}
    err = cliente_api.get("/entrada/mensajes", params={"estado": "error"}).json()[0]
    assert "Ollama" in err["error"]


def test_esquema_para_ollama():
    esquema = extraccion.esquema_ollama()
    # Todos los campos obligatorios (aunque admitan null), también en las líneas
    assert set(esquema["required"]) == set(esquema["properties"])
    linea = esquema["$defs"]["LineaExtraida"]
    assert set(linea["required"]) == set(linea["properties"])
    assert "nueva_solicitud" in str(esquema["properties"]["tipo"])
    # La salida con nulls explícitos se valida bien
    Extraccion.model_validate_json(
        '{"tipo":"otro","cliente":null,"proveedor":null,"id_oferta":null,"resultado":null,'
        '"motivo":null,"precio_competencia":null,"valido_hasta":null,"lineas":[],'
        '"resumen":"x"}')


@pytest.mark.skipif(not os.environ.get("BOLCASE_TEST_OLLAMA"),
                    reason="Define BOLCASE_TEST_OLLAMA=1 con Ollama en marcha")
def test_ollama_real():
    x = extraccion.extrae("Me pasas precio de 2 ruedas 29,5-25 EMR09?", "whatsapp",
                          "600000113", {})
    assert x.tipo == "nueva_solicitud"
    assert x.lineas and x.lineas[0].medida.replace(" ", "") == "29,5-25"


def test_filtra_medidas_que_no_estan_en_el_texto():
    x = Extraccion(tipo="nueva_solicitud", resumen="r", lineas=[
        LineaExtraida(medida="26,5-25"), LineaExtraida(medida="29,5-25")])
    y = extraccion.filtra_medidas("Tienes 26,5-25 en Michelin? Dame precio de dos", x)
    assert [ln.medida for ln in y.lineas] == ["26,5-25"]
    assert extraccion.medidas_en_texto("2 de 35/65-33 y una 24.00-35") == {"35/65-33", "24-35"}
