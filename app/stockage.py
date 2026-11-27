"""Base propre à l'agent (journal, avis, sources URL, apprentissage) — la base de l'AFI reste en lecture seule.

Le chemin vient de la configuration (`AGENT_DB`), ce qui permet aux tests et aux mesures d'utiliser une base isolée.
"""
import sqlite3
from pathlib import Path

from app.config import get_settings


def chemin() -> Path:
    return Path(get_settings().agent_db)


def connexion() -> sqlite3.Connection:
    p = chemin()
    p.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(p, timeout=10)
    con.row_factory = sqlite3.Row
    return con


def ajouter_colonne(con: sqlite3.Connection, table: str, colonne: str, definition: str) -> None:
    """Migration douce : ajoute une colonne si elle manque."""
    if colonne not in {r[1] for r in con.execute(f"PRAGMA table_info({table})")}:
        con.execute(f"ALTER TABLE {table} ADD COLUMN {colonne} {definition}")
