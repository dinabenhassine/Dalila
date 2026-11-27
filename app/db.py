"""Accès aux données de l'AFI (lecture seule pour l'agent).

Règle du cahier des charges : tout chiffre, prix ou disponibilité vient de cette base,
jamais du moteur d'IA (BNF1).
"""
from functools import lru_cache

from sqlalchemy import Engine, create_engine, text

from app.config import get_settings


@lru_cache
def get_engine() -> Engine:
    url = get_settings().database_url
    kwargs = {"pool_pre_ping": True}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
    return create_engine(url, **kwargs)


def ping() -> bool:
    try:
        with get_engine().connect() as con:
            con.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


def fetch_all(sql: str, **params) -> list[dict]:
    with get_engine().connect() as con:
        return [dict(r._mapping) for r in con.execute(text(sql), params)]
