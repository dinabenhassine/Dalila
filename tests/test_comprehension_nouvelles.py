"""Généralisation : questions jamais vues (tests/jeu_nouvelles_questions.yaml).

Le jeu de test principal a servi à régler l'agent (121/121) ; sur 16 questions nouvelles, 7 erreurs avaient été
trouvées. Ce jeu-ci mesure ce qui arrive avec d'autres formulations, surtout en turc et en allemand
(suffixes, mots composés), avec les unités locales et les fautes de frappe.
"""
from pathlib import Path

import pytest
import yaml

from app.nlp.comprehension import analyser
from app.nlp.morpho import corriger, racine_de, racine_tr
from app.nlp.normalise import normalise

QUESTIONS = yaml.safe_load((Path(__file__).parent / "jeu_nouvelles_questions.yaml").read_text(encoding="utf-8"))["questions"]


@pytest.mark.parametrize("q", QUESTIONS, ids=[f"{q['lang']}-{i}" for i, q in enumerate(QUESTIONS)])
def test_question_nouvelle(q):
    a = analyser(q["t"])
    assert a.lang == q["lang"]
    if "intention" in q:
        assert a.intention == q["intention"]
    if "gouv" in q:
        assert q["gouv"] in a.gouvernorats
    if "surface" in q:
        assert a.surface_m2 == q["surface"]
    if "budget" in q:
        assert a.budget_dt == q["budget"]
    if "commodite" in q:
        assert a.commodite == q["commodite"]
    if "secteur" in q:
        assert a.secteur == q["secteur"]


@pytest.mark.parametrize("texte,attendu", [
    ("1.5 million dinars", "1.5 million dinars"),  # avant : « 1 5 million » = 5 millions
    ("3.000 m²", "3000 m2"), ("1,500 sqm", "1500 sqm"), ("2,5 ha", "2.5 ha"), ("Sfax.", "sfax"),
])
def test_nombres_normalises(texte, attendu):
    assert normalise(texte) == attendu


def test_racines_coherentes():
    assert racine_tr("arsalari") == racine_tr("arsasi") == racine_tr("arsa")
    assert racine_tr("sfaxta") == "sfax"
    assert racine_tr("satilik") != racine_tr("satin")  # « à vendre » ≠ « acheter »
    assert racine_de("grundstucke") == racine_de("grundstuck")


def test_faute_de_frappe_sans_deviner_en_cas_d_egalite():
    vocab = frozenset({"terrain", "airport", "apport"})
    assert corriger("terrrain", vocab) == "terrain"
    assert corriger("aiport", vocab) == "airport"  # préfixe commun le plus long
    assert corriger("zzzzzz", vocab) is None
