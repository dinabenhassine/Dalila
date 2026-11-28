"""Critères du guide d'évaluation du jury qui concernent Dalila (visiteurs, investisseurs, promoteurs).

Les marchés publics de l'AFI relèvent d'un autre agent, interne : Dalila n'en donne aucune donnée.
"""
import pytest

from app.pipeline import traiter
from app.redaction.format import en_bref, en_tableau, format_demande
from app.schemas import ChatRequest


def test_intention_reformulee_et_precisions_demandees():
    r = traiter(ChatRequest(message="Je cherche un terrain pour installer une usine dans la région de Sousse"))
    assert r.intention == "recherche_terrain" and "J'ai compris" in r.message
    assert "superficie" in r.message and "activité" in r.message and "[[LOT:" in r.message


def test_pas_de_reformulation_quand_tout_est_donne():
    r = traiter(ChatRequest(message="Je veux créer une unité de transformation d'huile d'olive. J'ai besoin d'environ "
                                    "3 000 m² près de Sfax."))
    assert "J'ai compris" not in r.message


def test_etapes_sous_forme_de_tableau():
    r = traiter(ChatRequest(message="Résume-moi les étapes sous forme de tableau."))
    assert "| # | Étape | Détail |" in r.message and "| 1 | Dépôt de la demande |" in r.message


def test_etapes_en_bref():
    r = traiter(ChatRequest(message="Quelles sont les étapes pour acquérir un lot ? en bref"))
    assert "1. Dépôt de la demande" in r.message and "formulaire de demande" not in r.message


def test_hors_sujet_refuse_poliment():
    r = traiter(ChatRequest(message="Peux-tu résoudre 2x + 5 = 15 ?"))
    assert r.source == "secours" and "pas conçue" in r.message and "marchés publics" not in r.message


@pytest.mark.parametrize("question", [
    "Présente les marchés les plus critiques et prépare une synthèse pour la Direction Générale.",
    "L'AFI souhaite acquérir 50 ordinateurs. Aide-moi à préparer ce marché.",
    "Comment participer aux appels d'offres de l'AFI ?", "ما هي طلبات العروض الحالية؟", "Is there any AFI tender open?",
])
def test_marches_publics_hors_du_role_de_dalila(question):
    r = traiter(ChatRequest(message=question))
    assert r.intention == "marches_publics_hors_role" and "TUNEPS" in r.message.upper()
    assert "DT" not in r.message  # aucun montant ni donnée interne


def test_format_demande():
    assert format_demande("sous forme de tableau") == "tableau" and format_demande("en bref") == "court"
    assert format_demande("Lots à Sfax") is None


def test_mise_en_forme_generique():
    t = en_tableau("Étapes :\n1) Dépôt : formulaire\n2) Examen : comité\nFin")
    assert "| 1 | Dépôt | formulaire |" in t and t.endswith("Fin")
    assert en_bref("Titre\n1) Dépôt de la demande : formulaire long\n2) Examen par le comité, puis avis") == \
        "Titre\n1. Dépôt de la demande\n2. Examen par le comité"


def _conversation(*messages):
    h, r = [], None
    for m in messages:
        r = traiter(ChatRequest(message=m, history=h[-20:]))
        h += [{"role": "user", "content": m}, {"role": "assistant", "content": r.message}]
    return r


def test_correction_de_superficie_et_de_lieu_confirmee():
    r = _conversation("Je cherche un terrain de 3000 m² à Sfax", "en fait plutôt 5000 m²")
    assert "C'est noté" in r.message and "5" in r.message and "J'ai compris" not in r.message
    r = _conversation("Je cherche un terrain de 3000 m² à Sfax", "et à Sousse ?", "non, finalement à Kairouan")
    assert r.intention == "recherche_terrain" and "Kairouan au lieu de Sousse" in r.message


def test_documents_sans_lieu_demande_le_type_de_zone():
    r = traiter(ChatRequest(message="Quels documents faut-il pour acquérir un lot industriel ?"))
    assert "où se situe votre projet" in r.message and "[[CHOIX:Zone littorale ou Grand Tunis]]" in r.message
    r = _conversation("Quels documents faut-il pour acquérir un lot industriel ?", "Zone littorale ou Grand Tunis")
    assert "zones littorales" in r.message and "développement régional :" not in r.message


def test_question_sur_une_personne_sans_fiche_hors_sujet():
    r = traiter(ChatRequest(message="Qui est le directeur général de l'AFI ?"))
    assert r.source == "secours" and "Attestation" not in r.message
