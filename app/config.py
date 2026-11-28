"""Réglages de l'agent, lus depuis l'environnement ou le fichier .env (BNF9, BNF10).

Aucune clé d'API n'est écrite dans le code : tout passe par la configuration.
Changer de moteur (IA, reconnaissance vocale, synthèse vocale) se fait ici, sans modifier le code.
"""
from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Données de l'AFI : SQLite en développement, MariaDB en production.
    # MariaDB : mysql+pymysql://user:mdp@hote:3306/afi?charset=utf8mb4
    database_url: str = "sqlite:///data/afi.db"

    # Langues actives (codes du champ `lang` du cahier des charges, §IV.3).
    langues_actives: list[str] = Field(default=["tn", "fr", "en", "ar", "dz", "ly", "de", "tr"])

    # Moteur d'IA principal et de secours.
    llm_provider: str = "gemini"  # gemini | ollama
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-2.5-flash"
    # Second LLM gratuit (console.groq.com) : pris dès que Gemini est saturé. Compréhension et traduction seulement.
    groq_api_key: str | None = None
    groq_model: str = "openai/gpt-oss-120b"  # modèle ouvert le plus capable de l'offre gratuite de Groq
    groq_model_secours: str = "llama-3.3-70b-versatile"
    # Ordre d'essai des LLM (compréhension, traduction, commandes) : Groq répond en moins d'une seconde.
    llm_ordre: list[str] = Field(default_factory=lambda: ["groq", "gemini"])
    ollama_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2"
    # Ollama llama3.2 (3B) traduit mal le tunisien et les textes juridiques (mesuré : contresens, 11 s) :
    # désactivé par défaut pour la traduction. Gemini est utilisé dès qu'une clé est fournie.
    ollama_traduction: bool = False
    traduction_timeout_s: float = 12.0
    # Compréhension des questions difficiles par Gemini (intention + entités seulement, jamais de chiffres) :
    # appelée seulement quand les règles ne savent pas répondre ; abandon au-delà du délai (réponse des règles).
    comprehension_llm: bool = True
    comprehension_llm_timeout_s: float = 4.0

    # Recherche par le sens (BF17) : modèle local, facultatif.
    embeddings_actifs: bool = True
    embeddings_modele: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    embeddings_cache: str = "data/modeles"
    # Calibrés sur le jeu de test : hors périmètre ≤ 0,44 (fiches) et ≤ 0,58 (sources) ; paraphrases justes ≥ 0,56.
    seuil_sens_connaissance: float = 0.55
    seuil_sens_source: float = 0.65

    # Sources web configurables (BF14, BF15, BNF14).
    sources_fichier: str = "config/sources.yaml"
    sources_timeout_s: float = 15.0
    sources_periode_jours: int = 7
    sources_lecture_auto: bool = True

    # Base propre à l'agent : journal, avis, sources URL, apprentissage.
    agent_db: str = "data/agent.db"

    # Apprentissage automatique (BF18, BF19, BNF18).
    apprentissage_auto: bool = True
    # Jeton de l'agent de l'AFI (supervision, connaissances, besoins) ; ADMIN_TOKEN garde en plus les paramètres.
    agent_token: str | None = None
    apprentissage_periode_heures: int = 24
    apprentissage_min_sessions: int = 3       # un ajout exige plusieurs conversations distinctes
    apprentissage_part_max_session: float = 0.5  # aucune conversation ne pèse plus de la moitié des preuves

    # Back-office : jeton exigé dans l'en-tête X-Admin-Token (aucun jeton configuré = administration désactivée).
    admin_token: str | None = None

    # Base des liens vers les documents de zone (zone_documents.fichier est un chemin relatif).
    documents_base_url: str = "https://carte.afi.nat.tn/"

    # Voix (interchangeables par configuration, BNF10).
    stt_provider: str = "whisper"  # whisper (modèles locaux) | azure | navigateur
    tts_provider: str = "edge"  # edge (gratuit, en ligne, repli piper) | piper (local) | azure | navigateur
    # Reconnaissance locale : Whisper-small affiné sur le tunisien (CTranslate2 int8, Apache-2.0).
    whisper_modele: str = "TheBiggyBang/whisper-small-tunisian-derja-ct2"
    whisper_langues: list[str] = Field(default=["tn", "dz", "ly", "ar", "fr", "en", "de", "tr"])
    whisper_langues_dialecte: list[str] = Field(default=["tn", "dz", "ly"])  # -> modèle tunisien
    whisper_modele_multilingue: str = "Systran/faster-whisper-small"  # fr, en, de, tr, arabe standard (MIT)
    voix_seuil_silence_db: float = -60.0  # en dessous : le micro n'a rien capté
    whisper_threads: int = 8
    voix_audio_max_s: int = 30
    ffmpeg: str = "ffmpeg"
    azure_speech_key: str | None = None
    azure_speech_region: str | None = None

    # Limites du contrat d'API (§IV.2).
    message_max_chars: int = 500
    history_max_messages: int = 20

    # Budget de temps de réponse à l'écrit (BNF2).
    reponse_timeout_s: float = 35.0

    # Contact de repli (BF6, BF24) — repris mot pour mot de la connaissance n° 26 de l'AFI.
    afi_contact: str = (
        "Agence Foncière Industrielle — 9 et 13 rue Chott Mariem, Montplaisir, 1002 Tunis Belvédère. "
        "Téléphone : +216 71 124 260 — formulaire de contact sur www.afi.nat.tn (rubrique Contact)."
    )

    # Origines autorisées à appeler le service (application Laravel de la carte).
    cors_origins: list[str] = Field(default=["https://carte.afi.nat.tn", "http://localhost:8000"])

    # Limitation de débit par adresse IP (requêtes par minute) — phase 6.
    debit_chat_par_minute: int = 30
    debit_voix_par_minute: int = 12
    debit_admin_par_minute: int = 120


@lru_cache
def get_settings() -> Settings:
    return Settings()
