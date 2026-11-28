"""Contrat d'API du flux de conversation (cahier des charges §IV.2, flux F01 à F06)."""
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.config import get_settings

Lang = Literal["tn", "fr", "en", "ar", "dz", "ly", "de", "tr"]


class HistoryItem(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=4000)


class Contexte(BaseModel):
    """F03 — ce que le visiteur voit sur la carte au moment de la question."""

    page: str | None = None
    zone_id: int | None = None
    lot_id: int | None = None
    favoris: list[int] = Field(default_factory=list)
    promoteur_id: int | None = None  # seulement si le promoteur est connecté


class ChatRequest(BaseModel):
    """F01/F02 — question écrite ou transcrite."""

    message: str = Field(min_length=1)
    history: list[HistoryItem] = Field(default_factory=list, max_length=60)  # au-delà : refus (charge, injection)
    lang: Lang | None = None  # langue de l'interface ; la langue réelle est détectée
    contexte: Contexte = Field(default_factory=Contexte)
    session_id: str | None = Field(default=None, max_length=64)
    voix: bool = False  # lecture à voix haute active : la réponse contient aussi sa version à lire (BF8)

    @field_validator("message")
    @classmethod
    def _limite_message(cls, v: str) -> str:
        v = v.strip()
        limite = get_settings().message_max_chars
        if not v:
            raise ValueError("message vide")
        if len(v) > limite:
            raise ValueError(f"message limité à {limite} caractères")
        return v

    @field_validator("history")
    @classmethod
    def _limite_history(cls, v: list[HistoryItem]) -> list[HistoryItem]:
        # On garde les 20 derniers messages au plus, sans rejeter la requête.
        return v[-get_settings().history_max_messages :]


Source = Literal["base", "connaissance", "source", "lots", "zone", "proximite", "service", "llm", "secours", "commande", "guard"]


class ChatResponse(BaseModel):
    """F04 — réponse avec balises [[ZONE:id:nom]], [[LOT:id:nom]], [[CHOIX:texte]], [[PDF:url:libellé]]."""

    message: str
    lang: Lang
    script: Literal["arabe", "latin", "arabizi"] = "latin"
    source: Source
    action: str | None = None  # ex. "ouvrir_zone:931006"
    log_id: int | None = None
    intention: str | None = None  # intention comprise (journal, analyse des besoins)
    ref: str | None = None  # document officiel qui a servi à répondre (K40 = fiche n° 40, S…, U…, C… article)
    duree_ms: float | None = None
    lecture: dict | None = None  # {texte, voix, repli, note_repli, moteur} si la lecture vocale est active


class ReclamationRequest(BaseModel):
    """Réclamation ou signalement « Dalila a mal répondu » (phase 4)."""

    type: str = Field(default="reclamation", pattern="^(mauvaise_reponse|reclamation)$")
    message: str = Field(min_length=1, max_length=2000)
    log_id: int | None = None
    session_id: str | None = Field(default=None, max_length=64)
    lang: str | None = Field(default=None, max_length=8)
    contact: str | None = Field(default=None, max_length=200)
    consentement_contact: bool = False


class AvisRequest(BaseModel):
    """F06 — avis du visiteur sur une réponse."""

    log_id: int
    utile: bool
    commentaire: str | None = Field(default=None, max_length=500)
