"""Commandes de conversation : traduis, pas compris, résume, répète, efface, corrige — le hors sujet reste refusé."""
import pytest

from app import commandes, llm
from app.pipeline import traiter
from app.schemas import ChatRequest


class Conv:
    def __init__(self):
        import uuid
        self.h, self.session = [], f"cmd-{uuid.uuid4().hex[:8]}"   # une conversation neuve par test

    def dire(self, q):
        r = traiter(ChatRequest(message=q, session_id=self.session, history=self.h))
        self.h += [{"role": "user", "content": q}, {"role": "assistant", "content": r.message}]
        return r


@pytest.fixture
def sans_llm(monkeypatch):
    monkeypatch.setattr(llm, "generer_texte", lambda *a, **k: (None, "aucun"))


@pytest.mark.parametrize("message,type_", [
    ("traduis en anglais", "traduire"), ("translate it to english", "traduire"), ("ترجم بالعربية", "traduire"),
    ("j'ai pas compris", "pas_compris"), ("ma fhemtech", "pas_compris"), ("explique plus simplement", "pas_compris"),
    ("I don't understand", "pas_compris"), ("résume", "resumer"), ("en bref ?", "resumer"), ("répète", "repeter"),
    ("efface la conversation", "effacer"), ("corrige : je veut un terain", "corriger")])
def test_detection(message, type_):
    assert commandes.detecter(message).type == type_


@pytest.mark.parametrize("message", ["explique-moi le COS de la zone de Gabès", "quels documents pour acheter un lot ?",
                                     "comment traduire mon projet en dossier APII pour une usine de textile à Sfax de 3000 m2 ?"])
def test_pas_de_faux_positif(message):
    c = commandes.detecter(message)
    assert c is None or c.type != "pas_compris"


def test_traduction_rejoue_la_question_sans_llm(sans_llm):
    c = Conv()
    c.dire("je cherche un terrain à Sfax de 3000 m2")
    r = c.dire("traduis en anglais")
    assert r.intention == "commande_traduire" and r.lang == "en" and "[[LOT:" in r.message and "plot" in r.message.lower()
    r = c.dire("ترجم بالعربية")
    assert r.lang == "ar" and "[[LOT:" in r.message


def test_pas_compris_et_resume_sans_llm(sans_llm):
    c = Conv()
    c.dire("j'ai un projet d'agroalimentaire propose moi un lot")
    r = c.dire("j'ai pas compris")
    assert r.intention == "commande_pas_compris" and r.message.startswith("Plus simplement") and "[[LOT:" in r.message
    assert c.dire("résume").message.startswith("En bref")
    assert c.dire("répète").message.startswith("Pour votre projet")


def test_reformulation_par_llm_sous_garde_fous(monkeypatch):
    c = Conv()
    c.dire("je cherche un terrain à Sfax de 3000 m2")
    monkeypatch.setattr(llm, "generer_texte", lambda p, *a, **k: ("Voici des lots ⟦0⟧ à Sfax.", "groq"))
    r = c.dire("explique plus simplement")
    assert r.source == "llm" and "Voici des lots" in r.message and "⟦" not in r.message
    monkeypatch.setattr(llm, "generer_texte", lambda p, *a, **k: ("Il y a 999 lots.", "groq"))  # chiffre inventé
    r = c.dire("j'ai pas compris")
    assert "999" not in r.message and r.source == "commande"


def test_effacer_et_corriger(sans_llm):
    c = Conv()
    r = c.dire("efface la conversation")
    assert r.action == "effacer_historique"
    assert "corrige :" in c.dire("corrige").message
    assert "indisponible" in c.dire("corrige : je veut un terain").message


def test_hors_sujet_toujours_refuse():
    r = Conv().dire("quelle est la capitale de la France ?")
    assert r.intention == "hors_perimetre"


def test_commandes_pendant_l_etude(sans_llm):
    c = Conv()
    c.dire("je veux faire un projet d'étude")
    r = c.dire("traduis en arabe")
    assert r.lang == "ar" and "1/10" in r.message
    assert c.dire("explique").intention == "commande_pas_compris"
    r = c.dire("donne moi les informations du promoteur du lot 14")
    assert r.intention == "confidentialite"
