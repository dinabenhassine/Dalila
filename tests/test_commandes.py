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


@pytest.mark.parametrize("message,type_,langue", [
    ("ich verstehe das nicht", "pas_compris", "de"), ("erkläre bitte", "pas_compris", "de"),
    ("fasse zusammen", "resumer", "de"), ("I don't get it", "pas_compris", "en"),
    ("açıklar mısın", "pas_compris", "tr"), ("özetler misin", "resumer", "tr"),
    ("je n'ai rien compris", "pas_compris", "fr"), ("ma fhemtech", "pas_compris", "tn"), ("لم أفهم", "pas_compris", "ar"),
])
def test_commandes_dans_chaque_langue(message, type_, langue):
    c = commandes.detecter(message)
    assert c and c.type == type_ and c.langue == langue


@pytest.mark.parametrize("message", ["explique-moi le COS de Gabès", "résume la procédure d'acquisition",
                                     "erkläre mir die Zone in Sfax"])
def test_question_metier_pas_une_commande(message):
    assert commandes.detecter(message) is None


def test_resume_dans_la_langue_de_la_commande(sans_llm):
    c = Conv()
    c.dire("Quels documents faut-il pour acheter un lot ?")
    for message, langue in (("ich verstehe das nicht", "de"), ("fasse zusammen", "de"), ("özetler misin", "tr")):
        r = c.dire(message)
        assert r.lang == langue and r.intention.startswith("commande_")
    assert "Unterlagen" in c.h[3]["content"]  # le résumé allemand reprend la réponse régénérée en allemand


@pytest.mark.parametrize("message,langue", [("je veux m'investir", "fr"), ("I want to invest", "en"),
                                            ("ich möchte investieren", "de"), ("n7eb nestathmer fi tounes", "tn"),
                                            ("أريد الاستثمار", "ar")])
def test_investir_conseil_puis_secteur(message, langue):
    c = Conv()
    r = c.dire(message)
    assert r.intention == "qualification_projet" and r.lang == langue and r.message.count("[[CHOIX:") >= 5
    bouton = r.message.split("[[CHOIX:")[1].split("]]")[0]
    r2 = c.dire(bouton)  # clic sur le premier secteur proposé
    assert "[[LOT:" in r2.message


@pytest.mark.parametrize("message,secteur", [
    ("j'ai un projet agro, propose des lots qui correspondent", "agroalimentaire"),
    ("j ai un projet agroalimantaire propose moi un lot", "agroalimentaire"),
    ("j'ai un projet électrique propose moi des lots", "électrique"),
    ("3andi machrou3 agro, chnowa a7sen lot?", "ghidha2iya"),
    ("عندي مشروع في الكهرباء، شنوة أحسن مقسم؟", "الكهرباء"),
    ("Ich habe ein Elektrik-Projekt, welches Grundstück empfehlen Sie?", "Elektrik"),
])
def test_recommandation_par_secteur_avec_pourquoi(message, secteur):
    r = Conv().dire(message)
    assert r.intention == "qualification_projet" and r.message.count("[[LOT:") >= 3 and secteur in r.message
    assert "/100" in r.message
