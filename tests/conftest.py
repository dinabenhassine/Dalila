"""Réglages communs des tests : jamais d'appel au vrai moteur de traduction (quota, coût, reproductibilité)."""
import pytest

from app import llm


@pytest.fixture(autouse=True)
def _sans_traduction_reelle(monkeypatch, tmp_path):
    monkeypatch.setattr(llm, "_CACHE_FICHIER", tmp_path / "traductions_test.json")
    monkeypatch.setattr(llm, "_cache", None)
    monkeypatch.setattr(llm, "disponible", lambda: False)
