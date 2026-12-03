from datetime import date, timedelta


def test_salud(cliente_api):
    assert cliente_api.get("/salud").json() == {"estado": "ok"}


def test_clave_api(cliente_api, monkeypatch):
    monkeypatch.setenv("BOLCASE_API_KEY", "secreta")
    assert cliente_api.get("/salud").status_code == 401
    assert cliente_api.get("/salud", headers={"X-API-Key": "mal"}).status_code == 401
    assert cliente_api.get("/salud", headers={"X-API-Key": "secreta"}).status_code == 200


def test_mensaje_idempotente_y_remitente(cliente_api):
    cliente_api.post("/contactos", json={"tipo": "cliente", "codigo": "cliente 13",
                                         "telefono": "+34 600 111 113"})
    cliente_api.post("/contactos", json={"tipo": "proveedor", "codigo": "PROVEEDOR ITR",
                                         "email": "Ventas@Proveedor-ITR.example"})
    m = {"canal": "whatsapp", "remitente": "600111113", "texto": "Precio 2 ruedas 29,5-25?",
         "id_externo": "wamid.1"}
    r1 = cliente_api.post("/entrada/mensaje", json=m)
    assert r1.status_code == 201
    assert r1.json()["cliente"] == "CLIENTE 13" and not r1.json()["duplicado"]
    r2 = cliente_api.post("/entrada/mensaje", json=m)  # N8N reintenta
    assert r2.json()["duplicado"] and r2.json()["id"] == r1.json()["id"]
    r3 = cliente_api.post("/entrada/mensaje", json={
        "canal": "correo", "remitente": "ventas@proveedor-itr.example", "texto": "Precio..."})
    assert r3.json()["proveedor"] == "PROVEEDOR ITR"
    pend = cliente_api.get("/entrada/mensajes", params={"estado": "pendiente"}).json()
    assert len(pend) == 2


def test_validacion(cliente_api):
    assert cliente_api.post("/entrada/mensaje", json={"canal": "fax", "remitente": "x",
                                                      "texto": "y"}).status_code == 422
    malo = {"cliente": "CLIENTE 1", "lineas": [{"medida": "29,5-25", "marca": "ITR",
                                                "pcompra": -5, "pvp": 100}]}
    assert cliente_api.post("/ofertas", json=malo).status_code == 422
    assert cliente_api.post("/ofertas", json={"cliente": "CLIENTE 1", "lineas": []}
                            ).status_code == 422


def test_solicitud_oferta_respuesta(cliente_api):
    msg = cliente_api.post("/entrada/mensaje", json={
        "canal": "whatsapp", "remitente": "600", "texto": "2 ruedas 29,5-25 EMR09"}).json()
    sid = cliente_api.post("/solicitudes", json={
        "cliente": "cliente 13", "canal": "whatsapp", "mensaje_id": msg["id"],
        "lineas": [{"medida": "29,5-25", "modelo": "emr09", "marca": "ITR", "cantidad": 2}]}
    ).json()["id"]
    s = cliente_api.get(f"/solicitudes/{sid}").json()
    assert s["lineas"][0]["medida_key"] == "29.5-25" and s["lineas"][0]["modelo"] == "EMR09"
    assert cliente_api.get("/entrada/mensajes", params={"estado": "procesado"}).json()

    of = cliente_api.post("/ofertas", json={
        "cliente": "CLIENTE 13", "solicitud_id": sid, "canal": "whatsapp", "fecha": "2026-12-03",
        "lineas": [{"medida": "29,5-25", "modelo": "EMR09", "marca": "ITR", "pcompra": 2035.22,
                    "pvp": 2510},
                   {"medida": "29,5-25", "modelo": "EMR06", "marca": "ITR", "pcompra": 2275,
                    "pvp": 2800}]}).json()
    assert of["id_oferta"] == "C13-20261203"
    assert cliente_api.get(f"/solicitudes/{sid}").json()["estado"] == "ofertada"
    # Segunda oferta el mismo día: id distinto
    of2 = cliente_api.post("/ofertas", json={
        "cliente": "CLIENTE 13", "fecha": "2026-12-03",
        "lineas": [{"medida": "26,5-25", "marca": "ITR", "pcompra": 1500, "pvp": 1800}]}).json()
    assert of2["id_oferta"] == "C13-20261203-2"

    # Acepta la EMR09: la EMR06 queda como alternativa no elegida
    r = cliente_api.post(f"/ofertas/{of['id_oferta']}/respuesta",
                         json={"resultado": "aceptada", "linea_id": of["lineas"][0]})
    assert r.json()["lineas_actualizadas"] == 1
    lineas = {ln["modelo"]: ln["resultado"] for ln in
              cliente_api.get(f"/ofertas/{of['id_oferta']}").json()}
    assert lineas == {"EMR09": "aceptada", "EMR06": "perdida_por_alternativa_propia"}

    r = cliente_api.post(f"/ofertas/{of2['id_oferta']}/respuesta", json={
        "resultado": "rechazada", "motivo": "precio", "precio_competencia": 1700})
    ln = cliente_api.get(f"/ofertas/{of2['id_oferta']}").json()[0]
    assert ln["resultado"] == "rechazada" and ln["precio_competencia"] == 1700

    assert cliente_api.post("/ofertas/NOEXISTE/respuesta",
                            json={"resultado": "aceptada"}).status_code == 404
    assert cliente_api.post(f"/ofertas/{of['id_oferta']}/respuesta",
                            json={"resultado": "aceptada", "linea_id": 9999}).status_code == 404


def test_precios_proveedor(cliente_api):
    hoy = date.today()
    base = {"proveedor": "PROVEEDOR ITR", "medida": "29,5-25", "marca": "ITR", "origen": "correo"}
    cliente_api.post("/precios-proveedor", json={**base, "modelo": "EMR09", "precio": 2035.22,
                                                 "fecha": str(hoy - timedelta(days=40))})
    cliente_api.post("/precios-proveedor", json={**base, "modelo": "EMR06", "precio": 2275})
    cliente_api.post("/precios-proveedor", json={
        **base, "modelo": "EMR09", "precio": 2090, "fecha": str(hoy),
        "valido_hasta": str(hoy - timedelta(days=1))})
    u = cliente_api.get("/precios-proveedor/ultimo",
                        params={"medida": "29,5-25 EMR09", "marca": "itr", "modelo": "EMR09"}
                        ).json()
    assert u["precio"] == 2090 and u["dias"] == 0 and u["caducado"]
    assert cliente_api.get("/precios-proveedor/ultimo",
                           params={"medida": "20,5-25"}).status_code == 404


def test_llamada(cliente_api):
    r = cliente_api.post("/llamadas", json={
        "cliente": "cliente 18", "tipo": "respuesta_oferta",
        "resumen": "Le parece caro; competencia a 3.300 €",
        "datos": {"resultado": "contraoferta", "precio_competencia": 3300}})
    assert r.status_code == 201
    msgs = cliente_api.get("/entrada/mensajes").json()
    assert msgs[0]["canal"] == "llamada" and msgs[0]["estado"] == "procesado"


def test_importar_historico(cliente_api):
    r = cliente_api.post("/historico/importar").json()
    assert r["ofertas"] == 44 and r["precios_proveedor"] > 30
    of = cliente_api.get("/ofertas", params={"cliente": "CLIENTE 05"}).json()
    assert {o["resultado"] for o in of} >= {"aceptada"}
    # Reimportar no duplica y respeta lo registrado por la API
    cliente_api.post("/ofertas", json={"cliente": "CLIENTE 05", "lineas": [
        {"medida": "20,5-25", "marca": "ITR", "pcompra": 760, "pvp": 1100}]})
    cliente_api.post("/historico/importar")
    assert len(cliente_api.get("/ofertas").json()) == 45
    u = cliente_api.get("/precios-proveedor/ultimo", params={"medida": "29,5-25", "marca": "ITR",
                                                             "modelo": "EMR09"}).json()
    assert u["precio"] == 2035.22 and u["origen"] == "historico"
