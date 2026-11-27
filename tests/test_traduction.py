"""Traduction des textes officiels (fiches, pièces, étapes) : logique vérifiée avec un moteur simulé."""
import pytest

from app import llm
from app.pipeline import traiter
from app.schemas import ChatRequest

APPELS: list[str] = []


@pytest.fixture
def moteur_simule(monkeypatch, tmp_path):
    """Remplace Gemini par une « traduction » qui garde les jetons ⟦n⟧ et marque la langue demandée."""
    APPELS.clear()
    monkeypatch.setattr(llm, "_CACHE_FICHIER", tmp_path / "traductions.json")
    monkeypatch.setattr(llm, "_cache", None)
    monkeypatch.setattr(llm, "traduction_validee", lambda texte, langue: None)  # chemin moteur testé seul
    monkeypatch.setattr(llm, "disponible", lambda: True)

    def generer(prompt: str, timeout: float) -> str:
        langue = next(code for code, nom in llm.NOMS_LANGUES.items() if f"into {nom}" in prompt)
        APPELS.append(langue)
        return f"[{langue.upper()}] " + prompt.split("---\n", 1)[1]
    monkeypatch.setattr(llm, "_generer", generer)
    # En production, la traduction manquante est préparée en arrière-plan ; ici, tout de suite.
    monkeypatch.setattr(llm, "_traduire_en_fond", lambda texte, langue: llm.traduire(texte, langue, timeout=5))


def deux_fois(question: str):
    """1re question : texte français et traduction préparée ; 2e question : texte traduit."""
    premier = traiter(ChatRequest(message=question))
    return premier, traiter(ChatRequest(message=question))


@pytest.mark.parametrize("question, langue", [
    ("ما هي الوثائق المطلوبة لتقديم الطلب؟", "AR"),
    ("What documents are needed for the land status certificate?", "EN"),
    ("9addech tetkallef chhedet el wadh3iya el 3a9ariya?", "AR"),   # arabizi tunisien -> arabe standard
    ("Wie viel kostet eine Bescheinigung über die Grundstückssituation?", "DE"),
    ("Arsa durum belgesi ne kadar tutuyor?", "TR"),
])
def test_texte_officiel_traduit_dans_la_langue_du_visiteur(moteur_simule, question, langue):
    _, r = deux_fois(question)
    assert f"[{langue}]" in r.message                 # le texte officiel passe par la traduction, vers la bonne langue
    assert "(" in r.message and ("prevails" in r.message or "المرجع" in r.message or "maßgeblich" in r.message
                                 or "esastır" in r.message or "marja3" in r.message)


def test_les_chiffres_restent_ceux_du_texte_officiel(moteur_simule):
    premier, r = deux_fois("How much does a land status certificate cost?")
    assert "50" in premier.message and "50" in r.message and "[EN]" in r.message


def test_traduction_qui_perd_un_chiffre_est_rejetee(monkeypatch, tmp_path):
    monkeypatch.setattr(llm, "_CACHE_FICHIER", tmp_path / "t.json")
    monkeypatch.setattr(llm, "_cache", None)
    monkeypatch.setattr(llm, "traduction_validee", lambda texte, langue: None)  # chemin moteur testé seul
    monkeypatch.setattr(llm, "disponible", lambda: True)
    monkeypatch.setattr(llm, "_generer", lambda p, t: "Fee: TND")  # le jeton du montant a disparu
    assert llm.traduire("Frais : 50 DT", "en") is None


def test_le_visiteur_n_attend_jamais_la_traduction(monkeypatch, tmp_path):
    monkeypatch.setattr(llm, "_CACHE_FICHIER", tmp_path / "t.json")
    monkeypatch.setattr(llm, "_cache", None)
    monkeypatch.setattr(llm, "traduction_validee", lambda texte, langue: None)  # chemin moteur testé seul
    monkeypatch.setattr(llm, "disponible", lambda: True)
    demandes = []
    monkeypatch.setattr(llm, "_traduire_en_fond", lambda t, l: demandes.append(l))
    r = traiter(ChatRequest(message="ما هي الوثائق المطلوبة لتقديم الطلب؟"))
    assert "Documents requis" in r.message and demandes == ["ar", "ar"]  # 2 fiches mises en traduction


def test_une_seule_traduction_par_texte_et_par_langue(moteur_simule):
    traiter(ChatRequest(message="ما هي الوثائق المطلوبة لتقديم الطلب؟"))
    n = len(APPELS)
    traiter(ChatRequest(message="شنوة الوثائق المطلوبة لتقديم الطلب؟"))  # tunisien : même cible (arabe), cache
    assert len(APPELS) == n


def test_sans_moteur_le_francais_reste_avec_une_mention(monkeypatch, tmp_path):
    monkeypatch.setattr(llm, "_CACHE_FICHIER", tmp_path / "vide.json")
    monkeypatch.setattr(llm, "_cache", None)
    monkeypatch.setattr(llm, "traduction_validee", lambda texte, langue: None)  # chemin moteur testé seul
    monkeypatch.setattr(llm, "disponible", lambda: False)
    r = traiter(ChatRequest(message="ما هي الوثائق المطلوبة لتقديم الطلب؟"))
    assert "بالفرنسية" in r.message and "Documents requis" in r.message


def test_traduction_validee_servie_sans_moteur(monkeypatch, tmp_path):
    """Les fiches relues (app/redaction/traductions_validees.json) s'affichent traduites même sans clé Gemini."""
    monkeypatch.setattr(llm, "_CACHE_FICHIER", tmp_path / "vide.json")
    monkeypatch.setattr(llm, "_cache", None)
    monkeypatch.setattr(llm, "disponible", lambda: False)
    r = traiter(ChatRequest(message="ما هي الوثائق المطلوبة لتقديم الطلب؟"))
    assert "الوثائق المطلوبة" in r.message and "Documents requis" not in r.message
