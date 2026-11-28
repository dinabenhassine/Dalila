"""Phase 5 : voisinage du lot, demande d'acquisition préremplie (BF11), étude de projet guidée, suivi de dossier."""
import re

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app
from app.metier import voisinage
from app.metier.donnees import referentiel
from app.pipeline import traiter
from app.schemas import ChatRequest


@pytest.fixture
def base_isolee(monkeypatch, tmp_path):
    s = get_settings()
    monkeypatch.setattr(s, "agent_db", str(tmp_path / "agent.db"))
    monkeypatch.setattr(s, "admin_token", "jeton-test-12345")
    yield s


class Conversation:
    def __init__(self, session="s-test", contexte=None):
        self.session, self.contexte, self.historique = session, contexte, []

    def dire(self, message):
        r = traiter(ChatRequest(message=message, session_id=self.session, history=self.historique,
                                **({"contexte": self.contexte} if self.contexte else {})))
        self.historique += [{"role": "user", "content": message}, {"role": "assistant", "content": r.message}]
        return r


def _dispo():
    return {l.id for z in referentiel().zones.values() for l in z.lots_disponibles}


# --- Voisinage --------------------------------------------------------------------------------------------------------
def test_secteur_du_projet_et_incompatibilites():
    assert voisinage.secteur_du_projet("مصنع للتمور") == "agroalimentaire"
    assert voisinage.incompatibles("agroalimentaire", "chimie")
    assert voisinage.incompatibles("chimie", "pharmaceutique")
    assert not voisinage.incompatibles("textile", "mecanique")
    assert not voisinage.incompatibles(None, "chimie")


def test_lot_voisin_d_une_chimie_deconseille_pour_l_agroalimentaire():
    cible = next(l for zone in voisinage._lots_par_zone().values() for l in zone
                 if l.points and any(v.secteur == "chimie" for v in voisinage.voisins(l)))
    avis = voisinage.evaluer(cible, "agroalimentaire", _dispo())
    assert avis.verdict == "deconseille" and "chimie" in avis.conflits
    if avis.alternative:
        assert avis.alternative.lot_id != cible.lot_id and avis.alternative.zone_id == cible.zone_id
        assert not any(voisinage.incompatibles("agroalimentaire", v.secteur) for v in voisinage.voisins(avis.alternative))


@pytest.mark.parametrize("question,lang", [("qui sont les voisins du lot 32:2 à Gabès ?", "fr"),
                                           ("komşuları kim, lot 32:2 Gabes", "tr"),
                                           ("Who are the neighbours of plot 32:2 in Gabes?", "en")])
def test_voisinage_multilingue_sans_nom_d_entreprise(question, lang, base_isolee):
    r = Conversation().dire(question)
    assert r.intention == "voisinage" and r.lang == lang and "[[LOT:" in r.message
    # Confidentialité : aucun nom de promoteur ni intitulé de projet des lots voisins
    lot = voisinage.lot_par_numero(88888, "32:2")
    from app.db import fetch_all
    noms = [r["n"] for r in fetch_all("SELECT DISTINCT LOT_PROMOTEUR AS n FROM lots WHERE ZONE_ID = :z AND LOT_PROMOTEUR "
                                      "IS NOT NULL AND length(LOT_PROMOTEUR) > 3", z=lot.zone_id)]
    assert noms  # la zone a bien des promoteurs enregistrés : le test vérifie quelque chose
    assert not any(n in r.message for n in noms)


def test_voisinage_sans_lot_demande_lequel(base_isolee):
    r = Conversation().dire("je veux connaître les voisins")
    assert r.intention == "voisinage" and "[[LOT:" not in r.message


# --- Demande d'acquisition préremplie (BF11) ----------------------------------------------------------------------------
def test_demande_preremplie_puis_confirmee(base_isolee):
    from app import demandes
    c = Conversation("s-demande")
    c.dire("j'ai une usine de jus de fruits, je cherche un terrain à Gabès de 2000 m2 avec 25 emplois")
    r = c.dire("Préparer ma demande d'acquisition")
    assert r.intention == "demande_acquisition" and r.action.startswith("demande_brouillon:")
    assert "25" in r.message and "agroalimentaire" in r.message and "[[CHOIX:Confirmer ma demande]]" in r.message
    assert demandes.lister("confirmee") == []          # rien d'enregistré comme confirmé sans clic
    r = c.dire("Confirmer ma demande")
    ref = r.action.split(":", 1)[1]
    assert r.intention == "demande_confirmer" and ref in r.message
    d = demandes.lire(ref)
    assert d["statut"] == "confirmee" and d["emplois"] == 25 and d["secteur"] == "agroalimentaire"


def test_confirmer_sans_brouillon(base_isolee):
    r = Conversation("s-vide").dire("Confirmer ma demande")
    assert r.intention == "demande_confirmer" and r.action is None


def test_demande_en_derja_arabizi_avec_lot(base_isolee):
    r = Conversation("s-tn").dire("n7eb n7jez lot 10:18 fi gabes")
    assert r.intention == "demande_acquisition" and r.lang == "tn" and "[[LOT:" in r.message


def test_api_admin_demandes(base_isolee):
    c = Conversation("s-api")
    c.dire("n7eb n7jez lot 10:18 fi gabes")
    ref = c.dire("Nakked el matlab").action.split(":", 1)[1]
    client = TestClient(app)
    assert client.get("/admin/demandes").status_code == 401
    h = {"X-Admin-Token": "jeton-test-12345"}
    assert any(d["ref"] == ref for d in client.get("/admin/demandes", headers=h).json())
    assert client.post(f"/admin/demandes/{ref}", json={"statut": "transmise"}, headers=h).status_code == 200
    assert client.post(f"/admin/demandes/{ref}", json={"statut": "n_importe"}, headers=h).status_code == 400


# --- Étude de projet guidée ---------------------------------------------------------------------------------------------
def test_etude_complete_et_pdf(base_isolee):
    c = Conversation("s-etude")
    r = c.dire("je veux faire l'étude de mon projet")
    assert r.intention == "etude_projet" and "1/10" in r.message
    for rep in ["une usine de jus de fruits", "2000 m2", "Gabès", "25", "1,5 million de dinars", "Gaz naturel",
                "Totalement exportatrice", "Passer", "Plus tard"]:
        r = c.dire(rep)
        assert r.intention == "etude_projet", rep
    r = c.dire("Crédit bancaire")
    assert r.action.startswith("etude_terminee:") and "[[LOT:" in r.message and "APIA" in r.message
    assert "1 500 000" in r.message.replace(" ", " ") and "exportat" in r.message
    url = re.search(r"\[\[PDF:(/etude/[^:]+):", r.message).group(1)
    client = TestClient(app)
    p = client.get(url)
    assert p.status_code == 200 and p.content[:4] == b"%PDF"
    assert client.get("/etude/E000000-ABCDEF.pdf").status_code == 404


def test_etude_reponse_incomprise_puis_arret(base_isolee):
    c = Conversation("s-etude2")
    c.dire("projemi incele lütfen, tekstil fabrikası")          # activité déjà donnée : on passe à la question 2
    r = c.dire("bilmiyorum")
    assert r.lang == "tr" and "2/10" in r.message
    r = c.dire("Çalışmayı durdur")
    assert r.lang == "tr" and "durduruldu" in r.message
    assert c.dire("5000 m2").intention != "etude_projet"         # l'étude est terminée


def test_question_normale_pendant_l_etude(base_isolee):
    c = Conversation("s-etude3")
    c.dire("je veux faire l'étude de mon projet")
    r = c.dire("au fait, quels sont les avantages fiscaux pour les zones de développement régional à Kasserine ?")
    assert r.intention != "etude_projet"                        # question longue : réponse normale, étude en pause
    assert c.dire("fabrication de meubles").intention == "etude_projet"


# --- Promoteur : suivi de dossier ---------------------------------------------------------------------------------------
def test_suivi_dossier_honnete(base_isolee):
    r = Conversation().dire("où en est mon dossier ?")
    assert r.intention == "suivi_dossier" and "pas accès" in r.message
    r = Conversation(contexte={"promoteur_id": 7}).dire("what is the status of my application?")
    assert r.intention == "suivi_dossier" and "logged in" in r.message


def test_favoris_du_promoteur(base_isolee):
    lid = next(iter(_dispo()))
    r = Conversation(contexte={"promoteur_id": 7, "favoris": [lid]}).dire("mes favoris")
    assert r.intention == "favoris" and f"[[LOT:{lid}:" in r.message and "disponible" in r.message
    r = Conversation().dire("show my favourites")
    assert r.intention == "favoris" and "no favourite" in r.message
