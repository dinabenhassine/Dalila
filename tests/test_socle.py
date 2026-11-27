"""Tests du socle (phase 0) : contrat d'API, robustesse et cohérence du jeu de test."""
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from app.db import fetch_all
from app.main import app

client = TestClient(app)
LANGS = {"tn", "fr", "en", "ar", "dz", "ly", "de", "tr"}
JEU = yaml.safe_load((Path(__file__).parent / "jeu_de_test.yaml").read_text(encoding="utf-8"))


def test_health_lit_la_base():
    r = client.get("/health").json()
    assert r["database"] is True
    assert r["zones_visibles"] == 50
    assert r["connaissances"] > 0


def test_langues_actives():
    assert set(client.get("/langues").json()) == LANGS


HORS_PERIMETRE = {q["lang"]: q for sc in JEU["scenarios"] if sc["id"] == "S07" for q in sc["questions"]}


@pytest.mark.parametrize("lang", sorted(LANGS))
def test_hors_perimetre_contact_afi_dans_la_langue_du_visiteur(lang):
    """BF6 / BF24 : question hors données -> aucune invention, contact de l'AFI, dans la langue détectée."""
    q = HORS_PERIMETRE[lang]
    r = client.post("/chat", json={"message": q["texte"], "lang": lang if q.get("ambigu") else None})
    assert r.status_code == 200
    body = r.json()
    assert body["lang"] == lang and body["source"] == "secours"
    assert "+216 71 124 260" in body["message"]


def test_avis_enregistre():
    log_id = client.post("/chat", json={"message": "Bonjour"}).json()["log_id"]
    assert client.post("/avis", json={"log_id": log_id, "utile": True}).json() == {"enregistre": True}


def test_message_trop_long_refuse():
    r = client.post("/chat", json={"message": "x" * 501})
    assert r.status_code == 422


def test_historique_tronque_a_20():
    hist = [{"role": "user", "content": f"m{i}"} for i in range(30)]
    assert client.post("/chat", json={"message": "ok", "history": hist}).status_code == 200


def test_langue_inconnue_refusee():
    assert client.post("/chat", json={"message": "ok", "lang": "xx"}).status_code == 422


# --- Cohérence du jeu de test avec les données de l'AFI ---

@pytest.mark.parametrize("sc", JEU["scenarios"], ids=lambda s: s["id"])
def test_scenario_couvre_les_8_langues(sc):
    assert {q["lang"] for q in sc["questions"]} == LANGS
    for dialecte in ("tn", "dz", "ly"):
        scripts = {q["script"] for q in sc["questions"] if q["lang"] == dialecte}
        assert scripts == {"arabe", "arabizi"}, f"{sc['id']} {dialecte}"


def test_zones_attendues_existent_et_sont_visibles():
    for sc in JEU["scenarios"]:
        zones = sc["attendu"].get("zones_possibles")
        if not zones:
            continue
        rows = fetch_all(
            "SELECT code_zone, gouv_id, zone_show FROM zones WHERE code_zone IN ("
            + ",".join(str(int(z)) for z in zones) + ")"
        )
        assert len(rows) == len(zones)
        assert all(r["zone_show"] == 1 and r["gouv_id"] == sc["attendu"]["gouvernorat"] for r in rows)


def test_chiffres_attendus_presents_dans_la_connaissance():
    for sc in JEU["scenarios"]:
        cid, chiffres = sc["attendu"].get("connaissance_id"), sc["attendu"].get("chiffres", [])
        if not cid:
            continue
        rep = fetch_all("SELECT reponse FROM chatbot_connaissances WHERE id = :id", id=cid)[0]["reponse"]
        for c in chiffres:
            assert c in rep, f"{sc['id']} : « {c} » absent de la connaissance {cid}"
