"""Commandes de conversation : « traduis ça », « j'ai pas compris », « résume », « répète », « efface », « corrige : … ».

Ce ne sont pas des questions sur l'AFI mais des demandes sur la conversation elle-même : Dalila les exécute au lieu de
répondre « hors sujet ». Les questions sur un autre sujet (météo, sport…) restent refusées.

- Traduire la réponse précédente vers une des 8 langues : la question précédente est rejouée dans la langue demandée
  (mêmes données, mêmes gabarits : aucune invention possible, et sans LLM).
- Reformuler, résumer, traduire vers une autre langue, corriger un texte donné : LLM (Gemini puis Groq), avec les
  garde-fous habituels — chiffres, liens et balises protégés par des jetons, aucun nombre ajouté. Sans LLM, Dalila
  fait une version courte extraite de sa réponse, ou dit honnêtement que le service est indisponible.
"""
import re
from dataclasses import dataclass

from app.nlp.normalise import normalise

LANGUES_CIBLES = {
    "fr": ["francais", "french", "franzosisch", "fransizca", "الفرنسية", "بالفرنسية", "بالفرنساوي", "fransawi", "bel fransawi"],
    "en": ["anglais", "english", "englisch", "ingilizce", "الانجليزية", "الإنجليزية", "بالانجليزية", "بالانقليزية",
           "inglizi", "bel inglizi", "anglizi", "bel anglais"],
    "ar": ["arabe", "arabic", "arabisch", "arapca", "العربية", "بالعربية", "بالعربي", "3arbi", "bel 3arbi", "arbi"],
    "de": ["allemand", "german", "deutsch", "almanca", "الألمانية", "الالمانية", "بالألمانية", "almani"],
    "tr": ["turc", "turkish", "turkisch", "turkce", "التركية", "بالتركية", "turki"],
    "tn": ["tunisien", "derja", "darija tunisienne", "tunisian", "الدارجة", "بالتونسي", "التونسية", "tounsi", "bel tounsi"],
    "dz": ["algerien", "algerian", "الجزائرية", "dziri", "bel dziri"],
    "ly": ["libyen", "libyan", "الليبية", "libi", "bel libi"],
}
AUTRES_LANGUES = {"espagnol": "Spanish", "spanish": "Spanish", "italien": "Italian", "italian": "Italian",
                  "chinois": "Chinese", "chinese": "Chinese", "russe": "Russian", "russian": "Russian",
                  "portugais": "Portuguese", "portuguese": "Portuguese", "japonais": "Japanese", "japanese": "Japanese"}
NOMS_VARIANTES = {"fr": "French", "en": "English", "de": "German", "tr": "Turkish", "ar": "Modern Standard Arabic",
                  "tn": "Tunisian Arabic (Derja) written in Arabic script", "tn_az": "Tunisian Derja written in Latin letters (arabizi)",
                  "dz": "Algerian Arabic (Darja) in Arabic script", "dz_az": "Algerian Darja in Latin letters",
                  "ly": "Libyan Arabic in Arabic script", "ly_az": "Libyan Arabic in Latin letters"}

_MOTIFS = {
    "traduire": r"\b(tradui[st]?|traduire|traduction|translate|translation|ubersetze?n?|cevir|tarjem|terjem|tarjim)\b|ترجم|ترجملي",
    "pas_compris": r"(^\s*(explique|expliquez|explique moi|explique-moi|explain|explain it|erklar\w*|acikla|اشرح|اشرحلي|"
                   r"fassarli|fasarli|wadhahli|ochro7|echra7)\s*[?!.]*\s*$|pas compris|j ai pas compris|je n ai pas compris|comprends pas|comprend pas|didn ?t understand|"
                   r"don ?t understand|not clear|nicht verstanden|verstehe nicht|anlamadim|anlamadım|ma fhemt|mafhemt|"
                   r"ma fhmt|fhemtech|ما فهمتش|مافهمتش|لم أفهم|لم افهم|ما فهمت|"
                   r"\bexpli(que|quez|quer)\b.{0,15}\b(mieux|simplement|autrement|encore|ca|cela|ta reponse|plus)\b|"
                   r"\bexplain\b.{0,15}\b(again|simpl\w*|better|that|it)\b|\berklar\w*\b.{0,12}\b(einfacher|nochmal|das)\b|"
                   r"\b(daha basit|tekrar acikla|acikla)\b|اشرح|وضح|فسرلي|fasarli|fassarli|wadhahli|wad7li|ochro7|echra7)",
    "resumer": r"(\bresume\b|\bresumer\b|\bresumez\b|en bref|en resume|summari[sz]e|\bsummary\b|\btl ?dr\b|zusammenfass\w*|"
               r"\bozetle\b|\bozet\b|لخص|لخّص|باختصار|khtasar|lakhes|lakhasli)",
    "repeter": r"(\brepete\b|\brepeter\b|\brepetez\b|\brepeat\b|say it again|\bwiederhol\w*\b|\btekrarla\b|عاود|أعد|اعد|3awed|3awedli)",
    "effacer": r"((efface|supprime|vide|nettoie)\w*\s+(la |l |tout |toute |notre )?(conversation|discussion|historique|chat|tout)|"
               r"\b(clear|delete|reset)\s+(the\s+)?(chat|conversation|history)\b|\blosche\b.{0,12}\b(chat|verlauf)|"
               r"sohbeti sil|امسح المحادثة|فسخ المحادثة|fasakh el mo7adtha|amsa7 el mo7adtha|nouvelle conversation)",
    "corriger": r"(\bcorrige[rz]?\b|\bfixe[rz]?\b|\bcorrect\b|\bfix\b|\bkorrigiere\b|\bduzelt\b|صحح|صحّح|sa77a7|sa7a7)",
}
_COMPILES = {k: re.compile(v, re.I) for k, v in _MOTIFS.items()}


@dataclass
class Commande:
    type: str
    texte: str | None = None      # texte explicite à traiter (« traduis : … », « corrige "…" »)
    cible: str | None = None      # langue cible (code des 8 langues) ou nom anglais d'une autre langue
    autre_langue: bool = False


def _texte_explicite(message: str) -> str | None:
    m = re.search(r"[«\"“](.+?)[»\"”]", message, re.S)
    if m and len(m.group(1).strip()) > 1:
        return m.group(1).strip()
    if ":" in message:
        apres = message.split(":", 1)[1].strip()
        if len(apres) > 1:
            return apres
    return None


def _cible(norm: str, brut: str) -> tuple[str | None, bool]:
    for code, formes in LANGUES_CIBLES.items():
        if any(re.search(rf"(^|\s){re.escape(normalise(f))}($|\s)", norm) or f in brut for f in formes):
            return code, False
    for forme, nom in AUTRES_LANGUES.items():
        if re.search(rf"\b{forme}\b", norm):
            return nom, True
    return None, False


def detecter(message: str) -> Commande | None:
    """Commande de conversation, ou None. Seulement pour un message court (≤ 8 mots) ou avec un texte explicite
    (« traduis : … ») : « explique-moi le COS de Gabès » reste une question sur l'AFI."""
    brut = message.strip()
    norm = normalise(brut)
    explicite = _texte_explicite(brut)
    court = len(norm.split()) <= 8
    if not (court or explicite):
        return None
    for type_ in ("effacer", "traduire", "resumer", "repeter", "pas_compris", "corriger"):
        if _COMPILES[type_].search(norm) or _COMPILES[type_].search(brut):
            if type_ == "corriger" and not explicite and not court:
                return None
            cible, autre = _cible(norm, brut) if type_ == "traduire" else (None, False)
            return Commande(type_, explicite if type_ in ("traduire", "corriger", "resumer") else None, cible, autre)
    return None


def _est_reformulation(texte: str) -> bool:
    from app.redaction.textes import M
    entetes = {x for k in ("cmd_reformule", "cmd_resume") for x in M[k].values()}
    return any(texte.startswith(e) for e in entetes)


def derniere_reponse(historique: list[dict]) -> str | None:
    """Dernière réponse affichée (une traduction compte) ; une reformulation ou un résumé déjà faits sont sautés."""
    h = historique or []
    derniere = next((m["content"] for m in reversed(h) if m.get("role") == "assistant" and m.get("content")), None)
    if derniere and not _est_reformulation(derniere):
        return derniere
    for i in range(len(h) - 1, -1, -1):
        m = h[i]
        if m.get("role") == "user" and m.get("content") and not detecter(m["content"]):
            suite = next((x["content"] for x in h[i + 1:] if x.get("role") == "assistant" and x.get("content")), None)
            if suite:
                return suite
    return next((m["content"] for m in reversed(h) if m.get("role") == "assistant" and m.get("content")), None)


def derniere_question(historique: list[dict]) -> str | None:
    """Dernière vraie question du visiteur (les commandes elles-mêmes sont sautées)."""
    for m in reversed(historique or []):
        if m.get("role") == "user" and m.get("content") and not detecter(m["content"]):
            return m["content"]
    return None


# ------------------------------------------------------------------ exécution par LLM, sous garde-fous
_CONSIGNES = {
    "pas_compris": "Rewrite the assistant answer below more simply and clearly for an investor, in {langue}. "
                   "Use at most 6 short sentences.",
    "resumer": "Summarise the assistant answer below in {langue}, in at most 3 short bullet points starting with '- '.",
    "traduire": "Translate the text below into {langue}.",
    "corriger": "Correct the spelling and grammar of the text below. Keep its language and meaning. Return only the corrected text.",
}
_REGLES = ("\nRules: keep every token like ⟦0⟧, ⟦1⟧ exactly once and unchanged (they stand for numbers, links and "
           "buttons). Do not add any fact, number, name, price, deadline or advice that is not in the text. "
           "Return only the result, without introduction.\n\nTEXT:\n")


def par_llm(type_: str, texte: str, langue: str) -> str | None:
    from app import llm
    from app.redaction.garde_fous import AlterationDetectee, chiffres_inventes, proteger, restaurer
    protege, elements = proteger(texte)
    sortie, _ = llm.generer_texte(_CONSIGNES[type_].format(langue=langue) + _REGLES + protege, 15.0)
    if not sortie:
        return None
    try:
        resultat = restaurer(sortie.strip(), elements) if type_ in ("traduire", "corriger") else _restaurer_partiel(sortie, elements)
    except AlterationDetectee:
        return None
    if chiffres_inventes(resultat, texte):
        return None
    return resultat.strip()


def _restaurer_partiel(texte: str, elements: list[str]) -> str:
    """Reformulation et résumé peuvent omettre des éléments, jamais en inventer ni en dupliquer."""
    from app.redaction.garde_fous import AlterationDetectee
    vus = [int(i) for i in re.findall(r"⟦(\d+)⟧", texte)]
    if any(i >= len(elements) for i in vus) or len(vus) != len(set(vus)):
        raise AlterationDetectee("jeton inventé ou dupliqué")
    return re.sub(r"⟦(\d+)⟧", lambda m: elements[int(m.group(1))], texte)


def version_courte(texte: str, lignes_max: int = 5) -> str:
    """Sans LLM : première phrase de chaque paragraphe, en gardant les lignes de lots/zones (extrait, rien d'ajouté)."""
    sortie = []
    for para in [p for p in texte.split("\n\n") if p.strip()]:
        if para.lstrip().startswith("[[CHOIX:"):
            continue
        lignes = [l for l in para.split("\n") if l.strip() and not l.strip().startswith("(")]
        if not lignes:
            continue
        if any("[[LOT:" in l or "[[ZONE:" in l for l in lignes):
            sortie.append("\n".join(l for l in lignes[:3] if not l.strip().startswith(("pourquoi", "why"))))
        else:
            phrase = re.split(r"(?<=[.!?؟;])\s", lignes[0].strip(), maxsplit=1)[0]
            sortie.append(phrase if len(phrase) <= 260 else phrase[:257].rsplit(" ", 1)[0] + "…")
        if len(sortie) >= lignes_max:
            break
    return "\n\n".join(sortie)
