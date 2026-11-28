"""Exigences du cahier des charges vérifiées une à une (exemples « Comment le vérifier » du cahier, §IV.4 et §V)."""
import pytest
from fastapi.testclient import TestClient

from app.apprentissage import registre
from app.config import get_settings
from app.main import app
from app.pipeline import traiter
from app.schemas import ChatRequest

H = {"X-Admin-Token": "jeton-test-12345"}


@pytest.fixture
def base_isolee(monkeypatch, tmp_path):
    s = get_settings()
    monkeypatch.setattr(s, "agent_db", str(tmp_path / "agent.db"))
    monkeypatch.setattr(s, "admin_token", "jeton-test-12345")
    monkeypatch.setattr(s, "agent_token", "agent-afi-67890")
    for k in ("langues_actives", "stt_provider", "tts_provider", "comprehension_llm", "apprentissage_auto"):
        monkeypatch.setattr(s, k, getattr(s, k))
    registre.appliquer()
    yield s
    monkeypatch.undo()
    registre.appliquer()


def dire(message, session="s", contexte=None, history=None):
    return traiter(ChatRequest(message=message, session_id=session, history=history or [],
                               **({"contexte": contexte} if contexte else {})))


# BF1, BF2, BF3
def test_bf1_bf2_bf3_tunisien():
    r = dire("n7eb terrain f Sfax")
    assert (r.lang, r.script) == ("tn", "arabizi")
    a, b = dire("3andi projet sardine"), dire("عندي مشروع سردين")
    assert a.intention == b.intention == "qualification_projet"
    assert set(__import__("re").findall(r"\[\[LOT:(\d+)", a.message)) == set(__import__("re").findall(r"\[\[LOT:(\d+)", b.message))


# BF10 : « … m² près d'un port, moins cher possible » combine recherche, proximité et comparaison
def test_bf10_actions_enchainees():
    r = dire("je cherche 2000 m² près d'un port, le moins cher possible")
    assert r.intention == "recherche_terrain" and "port" in r.message and r.message.count("[[LOT:") >= 2


# BF22 dans les 8 langues
@pytest.mark.parametrize("question", [
    "La banque me demande un papier pour mon prêt", "The bank asks me for a paper for my loan",
    "البنك طلب مني وثيقة للقرض", "el bank tlab menni war9a lel crédit", "lbanka tlbet menni wra9 lel crédit",
    "البنكة طلبت مني ورقة للكريدي", "المصرف طالب مني ورقة عشان القرض", "Die Bank verlangt ein Papier für meinen Kredit",
    "Banka kredim için bir belge istiyor"])
def test_bf22_banque_papier(question):
    r = dire(question)
    assert r.intention == "choix_service" and r.message.count("[[CHOIX:") >= 2


# BF24 : service hors liste → contact, rien d'inventé, ajouté à l'analyse des besoins
@pytest.mark.parametrize("question", ["je veux un permis de pêche", "how do I get a visa?", "n7eb na3mel passeport",
                                      "أريد استخراج جواز سفر", "Ich brauche einen Aufenthaltstitel"])
def test_bf24_service_non_couvert(question, base_isolee):
    r = dire(question)
    assert r.intention == "service_non_couvert" and "+216" in r.message
    from app.apprentissage import moteur
    assert any(question in [e["question"] for e in g] for g in moteur.reperer(1)["groupes"]) or \
        any(e["question"] == question for e in moteur.reperer(1)["rates"])


# UC 10 : promoteur connecté — reprendre son projet d'une visite à l'autre
def test_uc10_reprendre_projet(base_isolee):
    ctx = {"promoteur_id": 42}
    dire("je veux faire l'étude de mon projet", session="visite1", contexte=ctx)
    dire("fabrication de meubles", session="visite1", contexte=ctx)
    r = dire("reprendre mon projet", session="visite2", contexte=ctx)
    assert r.intention == "reprendre_projet" and "2/10" in r.message
    r = dire("2000 m2", session="visite2", contexte=ctx)
    assert r.intention == "etude_projet" and "3/10" in r.message
    assert dire("reprendre mon projet", session="x").message.startswith("Pour reprendre")


def test_uc10_memoire_et_demandes(base_isolee):
    ctx = {"promoteur_id": 43}
    dire("j'ai une usine de jus de fruits, je cherche 2000 m2 à Gabès avec 25 emplois", session="v1", contexte=ctx)
    dire("Préparer ma demande d'acquisition", session="v1", contexte=ctx)
    r = dire("reprendre mon projet", session="v2", contexte=ctx)
    assert "agroalimentaire" in r.message and "2 000" in r.message.replace(" ", " ") and "D" in r.message
    r = dire("où en est mon dossier ?", session="v3", contexte=ctx)
    assert "à confirmer" in r.message


# UC 13 : synonyme ajouté par l'agent de l'AFI, contrôlé, versionné, annulable
def test_uc13_synonyme_manuel(base_isolee):
    c = TestClient(app)
    assert dire("nheb blassa fi monastir").intention != "recherche_terrain"
    r = c.post("/admin/synonymes", headers=H, json={"forme": "blassa", "concept": "Lot",
                                                    "exemples": ["nheb blassa fi monastir"]}).json()
    assert r["publie"], r
    assert dire("nheb blassa fi monastir").intention == "recherche_terrain"
    c.post(f"/admin/apprentissage/{r['id']}/annuler", headers=H, json={"motif": "test"})
    assert dire("nheb blassa fi monastir").intention != "recherche_terrain"
    assert c.post("/admin/synonymes", headers=H, json={"forme": "1500", "concept": "Lot"}).json()["publie"] is False
    assert c.post("/admin/connaissances/recharger", headers=H).json()["connaissances_actives"] >= 80


# UC 15 : besoins analysés
def test_uc15_besoins(base_isolee):
    dire("bonjour, je cherche un terrain à Sfax de 3000 m2", session="b1")
    dire("Préparer ma demande d'acquisition", session="b1")
    dire("merci beaucoup", session="b1")
    dire("je veux un permis de pêche", session="b2")
    b = TestClient(app).get("/admin/besoins", headers=H).json()
    conv = {x["stade"]: x for x in b["conversations"]}
    assert "demande" in conv and conv["demande"]["sentiment"] == "positif" and "Sfax" in conv["demande"]["gouvernorats"]
    assert any("permis de pêche" in q for x in b["conversations"] for q in x["sans_reponse"])


# UC 16 : paramètres sans modifier le code ; droits d'accès
def test_uc16_parametres_et_droits(base_isolee):
    c = TestClient(app)
    agent = {"X-Admin-Token": "agent-afi-67890"}
    assert c.get("/admin/besoins", headers=agent).status_code == 200      # l'agent de l'AFI supervise
    assert c.get("/admin/parametres", headers=agent).status_code == 401   # mais ne paramètre pas
    assert c.get("/admin/qui", headers=agent).json()["role"] == "agent"
    assert c.post("/admin/parametres", headers=H, json={"stt_provider": "inconnu"}).status_code == 400
    v = c.post("/admin/parametres", headers=H, json={"langues_actives": ["fr", "ar"], "stt_provider": "navigateur"}).json()
    assert v["valeurs"]["stt_provider"] == "navigateur" and get_settings().stt_provider == "navigateur"
    r = dire("Ich suche ein Grundstück in Bizerte")
    assert r.lang == "fr"                                                  # allemand désactivé : réponse en français
    c.post("/admin/parametres", headers=H, json={"langues_actives": ["tn", "fr", "en", "ar", "dz", "ly", "de", "tr"]})
    assert dire("Ich suche ein Grundstück in Bizerte").lang == "de"


# Recommandation par facteurs (« j'ai un projet agroalimentaire, proposez-moi un lot »)
def test_recommandation_par_facteurs():
    from app.metier import voisinage as vz
    from app.metier.recommandation import recommander
    recos = recommander("agroalimentaire", [], [], None, None)
    assert len(recos) == 4 and len({r.zone.id for r in recos}) == 4
    assert recos[0].note >= recos[-1].note and all(r.raisons for r in recos)
    for r in recos:   # aucun lot recommandé n'a de voisin incompatible
        lc = vz.lot(r.lot.id)
        assert not any(vz.incompatibles("agroalimentaire", v.secteur) for v in vz.voisins(lc))
    peche = recommander("peche", [], [], None, None)
    assert all((r.zone.commodites.get("port", ("", 999))[1] or 0) <= 50 for r in peche)
    r = dire("j'ai un projet d'agroalimentaire propose moi un lot")
    assert r.intention == "qualification_projet" and r.message.count("[[LOT:") >= 4 and "/100" in r.message


@pytest.mark.parametrize("question", ["où trouver les appels d'offres de l'AFI ?", "how can I bid on AFI tenders?",
                                      "طلبات العروض متاع الوكالة وين نلقاها"])
def test_marches_publics_tuneps(question):
    r = dire(question)
    assert r.intention == "marches_publics" and "tuneps.tn" in r.message


@pytest.mark.parametrize("texte,surface,gouv", [("je cherche deux mille mètres carrés à Sfax", 2000, 20),
                                                ("نحب أرض ألفين متر في جابس", 2000, 7),
                                                ("zouz alef metre fi sousse", 2000, 21),
                                                ("I need two thousand five hundred square meters", 2500, None)])
def test_nombres_parles_et_villes(texte, surface, gouv):
    from app.nlp.comprehension import extraire
    x = extraire(texte)
    assert x.get("surface_m2") == surface and (gouv is None or gouv in x["gouvernorats"])


@pytest.mark.parametrize("question,intention,gouv", [
    ("halo", "salutation", None), ("gunaydin", "salutation", None), ("bjr", "salutation", None),
    ("ich mochte ein los in bizert kaufen", "recherche_terrain", 6), ("ich möchte ein Los in süß kaufen", "recherche_terrain", 21),
    ("nhb nechri lot", "recherche_terrain", None), ("nhb ardh fy mestir", "recherche_terrain", 16)])
def test_fautes_et_formes_courtes(question, intention, gouv):
    from app.nlp.comprehension import analyser
    a = analyser(question, [], None)
    assert a.intention == intention and (gouv is None or gouv in a.gouvernorats)
