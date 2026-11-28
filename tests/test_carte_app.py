"""Interface carte React (/app) branchée sur le backend Dalila."""
import re

from fastapi.testclient import TestClient

from app.main import app

c = TestClient(app)


def test_page_et_ressources():
    r = c.get("/app")
    assert r.status_code == 200 and "server.arcgisonline.com" in r.headers["content-security-policy"]
    for chemin in re.findall(r'(?:src|href)="(/assets/[^"]+)"', r.text):
        assert c.get(chemin).status_code == 200


def test_zones_et_lots_sans_nom_d_entreprise():
    zones = c.get("/api/zones").json()
    assert len(zones) >= 40 and {"code_zone", "lat", "lng", "available_lots", "commodities"} <= set(zones[0])
    fc = c.get("/api/zones/88888/lots").json()
    assert fc["type"] == "FeatureCollection" and fc["features"]
    props = fc["features"][0]["properties"]
    assert set(props) == {"lot_id", "lot_num", "surface_m2", "status", "is_available", "price_m2", "estimated_price_dt",
                          "neighbor_sector"}


def test_chat_et_actions_carte():
    corps = {"message": "j'ai un projet d'agroalimentaire propose moi un lot", "history": [], "lang": "auto",
             "session_id": "app-1", "contexte": {"page": "carte"}}
    r = c.post("/carte/chatbot", json=corps).json()
    assert r["action"]["type"] == "highlight_lots" and len(r["action"]["cards"]) >= 4 and r["tts_text"]
    r = c.post("/carte/chatbot", json={**corps, "message": "efface la conversation"}).json()
    assert r["action"]["type"] == "clear_history"


def test_etude_et_demande():
    s = c.post("/api/study/start", json={"session_id": "app-2", "lang": "fr"}).json()
    assert s["current_question"]["step"] == 1
    for rep in ["fabrication de meubles", "2000", "Sfax", "20", "500000", "Passer", "Passer", "Passer", "Passer", "Passer"]:
        s = c.post(f"/api/study/{s['id']}/answer", json={"step": s["current_step"], "answer": rep}).json()
    assert s["status"] == "completed" and s["pdf_url"] and s["recommendations"]
    d = c.post("/api/acquisition/draft", json={"session_id": "app-3", "code_zone": 88888, "lot_ids": [],
                                               "promoter_name": "Nom Privé", "jobs_planned": 5}).json()
    assert d["promoter_name"] is None and d["status"] == "draft"   # l'identité n'est jamais enregistrée ici
    assert c.post(f"/api/acquisition/{d['id']}/confirm", json={"confirmed": True}).json()["status"] == "confirmed"


def test_langue_choisie_dans_le_menu_et_detection():
    base = {"message": "je cherche un terrain à Sousse", "history": [], "session_id": "app-4", "contexte": {"page": "carte"}}
    assert c.post("/carte/chatbot", json={**base, "lang": "auto"}).json()["detected_lang"] == "fr"
    r = c.post("/carte/chatbot", json={**base, "lang": "en"}).json()
    assert r["detected_lang"] == "en" and "plots" in r["message"].lower()
    r = c.post("/carte/chatbot", json={**base, "lang": "tn", "script": "arabizi"}).json()
    assert (r["detected_lang"], r["script"]) == ("tn", "arabizi")
    r = c.post("/carte/chatbot", json={**base, "lang": "tn", "script": "arabic"}).json()
    assert (r["detected_lang"], r["script"]) == ("tn", "arabic")
    assert c.post("/carte/chatbot", json={**base, "message": "hello", "lang": "auto"}).json()["detected_lang"] == "en"
    assert c.post("/carte/chatbot", json={**base, "message": "3aslema", "lang": "auto"}).json()["detected_lang"] == "tn"
