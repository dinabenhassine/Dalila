"""Phase 4 : compréhension par Gemini (simulé), réclamations, apprentissage automatique, back-office, erreurs."""
import json

import pytest
from fastapi.testclient import TestClient

from app import llm
from app.apprentissage import moteur, registre
from app.config import get_settings
from app.main import app
from app.nlp import comprehension_llm
from app.nlp.comprehension import analyser
from app.pipeline import traiter
from app.schemas import ChatRequest

client = TestClient(app)


@pytest.fixture
def base_isolee(monkeypatch, tmp_path):
    """Journal, réclamations et apprentissage dans une base temporaire ; surcouche rechargée après le test."""
    s = get_settings()
    monkeypatch.setattr(s, "agent_db", str(tmp_path / "agent.db"))
    monkeypatch.setattr(s, "admin_token", "jeton-test-12345")
    registre.appliquer()
    yield s
    monkeypatch.undo()
    registre.appliquer()


class _Reponse:
    def __init__(self, texte):
        self.status_code, self._t = 200, texte

    def json(self):
        return {"candidates": [{"content": {"parts": [{"text": self._t}]}}]}


@pytest.fixture
def gemini_simule(monkeypatch):
    """Gemini remplacé par des réponses fixes ; compte les appels."""
    appels = []
    reponses = {
        "presser des oranges": {"intention": "qualification_projet", "secteur": "agroalimentaire", "gouvernorats": [20]},
        "revendre": {"intention": "reglementation", "themes": ["obligations"], "prix": 999},
        "invente": {"intention": "inconnue", "secteur": "spatial"},
    }

    def appel(modele, prompt, timeout):
        appels.append(prompt)
        q = prompt.rsplit("Question:", 1)[1]
        for k, v in reponses.items():
            if k in q:
                return _Reponse("```json\n" + json.dumps(v) + "\n```")
        return _Reponse('{"intention": "connaissance"}')
    monkeypatch.setattr(llm, "disponible", lambda: True)
    monkeypatch.setattr(llm, "_appel_gemini", appel)
    monkeypatch.setattr(llm, "_liste_modeles", lambda: ["simule"])
    monkeypatch.setattr(get_settings(), "llm_provider", "gemini")
    monkeypatch.setattr(get_settings(), "gemini_api_key", "cle-de-test")
    monkeypatch.setattr(get_settings(), "groq_api_key", None)
    llm._epuises.clear()
    monkeypatch.setattr(llm, "_gemini_pause_jusqu_a", 0.0)
    comprehension_llm._cache.clear()
    return appels


# --- Compréhension par Gemini -------------------------------------------------------------------------------------------
def test_gemini_seulement_quand_les_regles_ne_savent_pas(gemini_simule):
    traiter(ChatRequest(message="je cherche un terrain à Sfax"))
    traiter(ChatRequest(message="Quelles sont les étapes pour acheter un lot ?"))
    assert gemini_simule == []  # questions claires : aucun appel, réponse immédiate


def test_gemini_comprend_une_question_imprevue(gemini_simule):
    question = "on veut presser des oranges pour en faire du nectar à Sfax, vous proposez quoi"  # « jus » est désormais connu des règles
    sans = traiter(ChatRequest(message=question.replace(" à Sfax", "")))  # règles seules : hors périmètre
    r = traiter(ChatRequest(message=question))
    assert r.intention == "qualification_projet" and r.source == "lots" and len(gemini_simule) == 2
    assert "agro" in r.message.lower() or "Sfax" in r.message


def test_valeurs_inventees_ignorees():
    d = comprehension_llm.valider({"intention": "inconnue", "secteur": "spatial", "gouvernorats": [99, "x", 20],
                                   "surface_m2": -5, "budget_dt": "beaucoup", "prix": 999})
    assert d["intention"] is None and d["secteur"] is None and d["gouvernorats"] == [20]
    assert d["surface_m2"] is None and d["budget_dt"] is None and "prix" not in d


def test_gemini_indisponible_garde_les_regles(monkeypatch):
    monkeypatch.setattr(llm, "disponible", lambda: True)
    monkeypatch.setattr(llm, "_liste_modeles", lambda: ["simule"])
    monkeypatch.setattr(llm, "_appel_gemini", lambda *a: (_ for _ in ()).throw(llm.httpx.ConnectTimeout("x")))
    monkeypatch.setattr(get_settings(), "gemini_api_key", "cle-de-test")
    monkeypatch.setattr(get_settings(), "groq_api_key", None)
    comprehension_llm._cache.clear()
    r = traiter(ChatRequest(message="xyzzy plugh"))
    assert r.source == "secours"  # aucune panne : la réponse des règles reste


# --- Réclamations et avis -----------------------------------------------------------------------------------------------
def test_reclamation_avec_contexte_et_contact(base_isolee):
    r = client.post("/chat", json={"message": "je cherche un terrain à Sfax", "session_id": "s1"}).json()
    rec = client.post("/reclamation", json={"type": "reclamation", "message": "Mon dossier n'avance pas",
                                            "log_id": r["log_id"], "contact": "+216 98 765 432",
                                            "consentement_contact": True}).json()
    sans = client.post("/reclamation", json={"type": "reclamation", "message": "Appelez-moi au 98765432",
                                             "contact": "+216 98 765 432"}).json()  # pas de consentement
    liste = client.get("/admin/reclamations", headers={"X-Admin-Token": "jeton-test-12345"}).json()
    par_id = {x["id"]: x for x in liste}
    assert par_id[rec["id"]]["question"] == "je cherche un terrain à Sfax"
    assert par_id[rec["id"]]["contact"] == "+216 98 765 432"
    assert par_id[sans["id"]]["contact"] is None and "98765432" not in par_id[sans["id"]]["message"]


def test_mauvaise_reponse_compte_comme_avis_negatif(base_isolee):
    r = client.post("/chat", json={"message": "je cherche un terrain à Sfax"}).json()
    client.post("/reclamation", json={"type": "mauvaise_reponse", "message": "je voulais près du port",
                                      "log_id": r["log_id"]})
    rates = moteur.reperer()["rates"]
    assert any(e["id"] == r["log_id"] and e["avis"] == -1 for e in rates)


# --- Apprentissage (BF18, BF19, BF21) ----------------------------------------------------------------------------------
def _conversations(n, mot="blassa"):
    villes = ["sfax", "sousse", "nabeul", "bizerte", "monastir"]
    for i in range(n):
        s = f"visiteur-{i}"
        traiter(ChatRequest(message=f"n7eb {mot} fi {villes[i]}", session_id=s))
        traiter(ChatRequest(message=f"n7eb terrain fi {villes[i]}", session_id=s))


def test_question_mal_comprise_puis_apprise_puis_annulee(base_isolee):
    test = "nheb blassa fi kairouan"
    assert analyser(test).intention != "recherche_terrain"
    _conversations(3)
    cr = moteur.executer()
    assert [(p["cle"], p["cible"]) for p in cr["publies"]] == [("blassa", "Lot")]
    assert analyser(test).intention == "recherche_terrain"
    registre.annuler(cr["publies"][0]["id"], "test")
    assert analyser(test).intention != "recherche_terrain"
    assert moteur.executer()["publies"] == []  # un ajout annulé n'est jamais réappris


def test_un_seul_visiteur_ne_fait_rien_apprendre(base_isolee):
    for i in range(6):
        traiter(ChatRequest(message=f"n7eb brokoli fi sfax {i}", session_id="un-seul"))
        traiter(ChatRequest(message="n7eb terrain fi sfax", session_id="un-seul"))
    assert moteur.executer()["publies"] == []


# --- Back-office --------------------------------------------------------------------------------------------------------
def test_back_office_protege(base_isolee):
    assert client.get("/admin/tableau").status_code == 401
    assert client.get("/admin/tableau", headers={"X-Admin-Token": "faux"}).status_code == 401
    t = client.get("/admin/tableau", headers={"X-Admin-Token": "jeton-test-12345"}).json()
    assert {"questions", "sans_bonne_reponse", "par_langue", "reclamations_nouvelles"} <= set(t)
    assert client.get("/admin").status_code == 200


def test_erreur_interne_tracee(base_isolee, monkeypatch):
    from app import agent
    monkeypatch.setitem(agent.HANDLERS, "recherche_terrain", lambda *a, **k: 1 / 0)
    r = traiter(ChatRequest(message="je cherche un terrain à Sfax"))
    assert r.intention == "erreur_interne" and r.source == "secours"
    erreurs = client.get("/admin/erreurs", headers={"X-Admin-Token": "jeton-test-12345"}).json()
    assert erreurs and "ZeroDivisionError" in erreurs[0]
