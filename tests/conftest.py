"""Réglages communs des tests : jamais d'appel au vrai moteur de traduction (quota, coût, reproductibilité)."""
import pytest

from app import llm


@pytest.fixture(autouse=True)
def _sans_traduction_reelle(monkeypatch, tmp_path):
    monkeypatch.setattr(llm, "_CACHE_FICHIER", tmp_path / "traductions_test.json")
    monkeypatch.setattr(llm, "_cache", None)
    monkeypatch.setattr(llm, "disponible", lambda: False)


@pytest.fixture(autouse=True)
def _debit_illimite_dans_les_tests(monkeypatch):
    """Les tests enchaînent des centaines de questions depuis la même adresse : pas de limitation de débit,
    sauf dans les tests de sécurité qui la réactivent."""
    from app import securite
    from app.config import get_settings
    s = get_settings()
    for k in ("debit_chat_par_minute", "debit_voix_par_minute", "debit_admin_par_minute"):
        monkeypatch.setattr(s, k, 10**9)
    securite.reinitialiser()
    yield
    securite.reinitialiser()
