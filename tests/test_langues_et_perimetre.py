"""Détection automatique, mélange de langues, hors périmètre, traduction des fiches, fautes en arabe et arabizi."""
import re

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.nlp.comprehension import analyser
from app.redaction.garde_fous import nombres

client = TestClient(app)


def chat(message, history=None):
    return client.post("/chat", json={"message": message, "history": history or []}).json()


# --- Hors périmètre : « je ne suis pas conçue pour ça », dans la langue du visiteur ------------------------------------
@pytest.mark.parametrize("q,lang,mot", [
    ("quel temps fait-il demain à Tunis ?", "fr", "pas conçue"),
    ("what's the weather like?", "en", "not designed"),
    ("Bugün hava nasıl?", "tr", "tasarlanmadım"),
    ("Wie wird das Wetter morgen?", "de", "nicht für diese Art"),
    ("chkoun rba7 el match lbare7?", "tn", "ma nejweb ch"),
    ("شنوة الطقس اليوم", "tn", "ما نجاوبش"),
    ("raconte moi une blague", "fr", "pas conçue"),
])
def test_hors_sujet(q, lang, mot):
    r = chat(q)
    assert r["intention"] == "hors_perimetre" and r["lang"] == lang and mot in r["message"]


def test_une_vraie_question_reste_traitee():
    assert chat("quels sont les avantages à Kasserine ?")["intention"] == "incitations"
    assert chat("Quel temps faut-il pour construire après l'achat d'un lot ?")["intention"] != "hors_perimetre"


# --- Mélange de langues et changement de langue -------------------------------------------------------------------------
@pytest.mark.parametrize("q,lang,script", [
    # Règle : la réponse part dans la langue qui a le plus de mots dans le message.
    ("bonjour, شنوة الوثائق المطلوبة pour acheter un lot ?", "fr", "latin"),   # 4 mots français, 3 arabes
    ("شنوة الوثائق المطلوبة باش نشري lot", "tn", "arabe"),                      # surtout de l'arabe
    ("نحب نعرف prix el m2 fi Sfax", "tn", "arabe"),
    ("n7eb na3ref el etapes mta3 el acquisition", "tn", "arabizi"),
    ("je veux an industrial plot near the port please", "en", "latin"),       # plus de mots anglais
    ("la banque tlbat menni war9a bach nedi le crédit", "dz", "arabizi"),     # algérien avec mots français
    ("ما هي الحوافز in Kasserine please", "ar", "arabe"),
    ("salut, ena n7eb na3ref les étapes d'acquisition", "tn", "arabizi"),
    ("I am looking for an arsa in Sfax", "en", "latin"),
])
def test_melange(q, lang, script):
    a = analyser(q)
    assert (a.lang, a.script) == (lang, script)


def test_changement_de_langue_dans_la_conversation():
    h = [{"role": "user", "content": "Sfax'ta arsa arıyorum"}, {"role": "assistant", "content": "..."}]
    assert chat("What are the steps to buy a plot?", h)["lang"] == "en"  # le visiteur change : on suit
    assert chat("Sousse ?", h)["lang"] == "tr"                           # message sans indice : on garde


# --- Fiches officielles traduites --------------------------------------------------------------------------------------
@pytest.mark.parametrize("q,debut", [
    ("What are the steps to buy a plot?", "Steps to acquire an industrial plot"),
    ("Arsa başvurusu nasıl yapılır?", "Sanayi arsası edinme adımları"),
    ("Welche Unterlagen brauche ich für ein Grundstück?", "Erforderliche Unterlagen"),
    ("kifech nechri ma9sem", "مراحل اقتناء مقسم صناعي"),  # dialecte : version en arabe standard
])
def test_fiche_traduite(q, debut):
    m = chat(q)["message"]
    assert debut in m and "Étapes d'acquisition" not in m and "Documents requis" not in m


def test_traduction_garde_les_chiffres():
    fr = chat("Quelles sont les étapes pour acheter un lot ?")["message"]
    en = chat("What are the steps to buy a plot?")["message"]
    assert {"30", "3"} <= nombres(fr) and {"30", "3"} <= nombres(en)


# --- Fautes d'orthographe en arabe et en arabizi ------------------------------------------------------------------------
@pytest.mark.parametrize("q,intention", [
    ("شنوة الاجرأت باش نشري مقسم", "procedure_acquisition"),
    ("نحب مقسم في صفاقص", "recherche_terrain"),
    ("n7eb ma9asm fi sfaks", "recherche_terrain"),
    ("documant necessaire pour l'acquisiton", "procedure_acquisition"),
])
def test_fautes(q, intention):
    assert analyser(q).intention == intention
