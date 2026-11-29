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
    "fr": ["francais", "french", "franzosisch", "franzosische", "fransizca", "fransizcaya", "الفرنسية", "بالفرنسية", "بالفرنساوي", "fransawi", "bel fransawi"],
    "en": ["anglais", "english", "englisch", "englische", "ingilizce", "ingilizceye", "الانجليزية", "الإنجليزية", "بالانجليزية", "بالانقليزية",
           "inglizi", "bel inglizi", "anglizi", "bel anglais"],
    "ar": ["arabe", "arabic", "arabisch", "arabische", "arapca", "arapcaya", "العربية", "بالعربية", "بالعربي", "3arbi", "bel 3arbi", "arbi"],
    "de": ["allemand", "german", "deutsch", "deutsche", "almanca", "almancaya", "الألمانية", "الالمانية", "بالألمانية", "almani"],
    "tr": ["turc", "turkish", "turkisch", "turkische", "turkce", "turkceye", "التركية", "بالتركية", "turki"],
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

# Formulations par langue : la langue de la commande dit dans quelle langue répondre (« erkläre bitte » → allemand),
# même quand la réponse précédente était en français. Textes normalisés (sans accents, minuscules).
_PAR_LANGUE = {
    "pas_compris": {
        "fr": r"\b(pas|rien|mal) (bien )?compris\b|\bcompren\w* (pas|rien)\b|\bj ai pas saisi\b|^\s*(explique|expliquez|explique moi|explique le|explique la)\s*[?!.]*\s*$|"
              r"\bexpli(que|quez|quer)\b.{0,15}\b(mieux|simplement|autrement|encore|ca|cela|ta reponse|plus|moi)\b|\bc est pas clair\b|\bpas clair\b|\bplus simple(ment)?\b",
        "en": r"\b(didn ?t|don ?t|do not|did not) (really )?(understand|get it|get that|follow)\b|\bnot clear\b|\bunclear\b|\bconfus\w*\b|"
              r"^\s*(explain|explain it|explain please|please explain)\s*[?!.]*\s*$|\bexplain\b.{0,15}\b(again|simpl\w*|better|that|it|more)\b|\bsimpler\b|\bwhat do you mean\b",
        "de": r"\bnicht (ganz |richtig )?verstanden\b|\bversteh\w* (das |es |dich |sie )?nicht\b|\bnicht klar\b|\berklar\w*\b|\beinfacher\b|\bwas meinst du\b|\bwie bitte\b",
        "tr": r"\banlamad\w*\b|\banlamiyorum\b|\banlayamadim\b|\bacikla\w*\b|\bdaha basit\w*\b|\bne demek\b|\bnet degil\b",
        "dz": r"\bma ?fham\w*\b|\bma ?fhemt?ch\b(?=.*\b(rani|wach)\b)",
        "ly": r"\bma ?fhim\w*\b|\bmish fahem\b|\bmush fahem\b",
        "tn": r"\bma ?fhem\w*\b|\bma ?fhmt\w*\b|\bfhemtech\b|\bfas+arli\b|\bwadh?ahli\b|\bwad7li\b|\bochro7\w*\b|\bechra7\w*\b|\bmouch wadh\w*\b|"
              r"ما ?فهمتش|ما ?فهمتهاش|فسرلي|وضحلي|اشرحلي",
        "ar": r"لم ا?أ?فهم|لا افهم|لا أفهم|اشرح|وضح|ما فهمت\b|بشكل ابسط|بشكل أبسط|غير واضح",
    },
    "resumer": {
        "fr": r"\bresume\w*\b|\ben bref\b|\ben resume\b|\ben quelques mots\b|\bplus court\b|\braccourci\w*\b|\bsynthese\b",
        "en": r"\bsummar\w*\b|\btl ?dr\b|\bin short\b|\bshorter\b|\bin brief\b|\bbriefly\b",
        "de": r"\bzusammenfass\w*\b|\bfass\w* (das |es )?zusammen\b|\bkurz gesagt\b|\bkurzer\b|\bkurzfassung\b|\bin kurze\b",
        "tr": r"\bozet\w*\b|\bkisaca\b|\bkisalt\w*\b",
        "dz": r"\bkhtasarli\b|\bkhtasar\b(?=.*\b(rani|wach)\b)",
        "ly": r"\bikhtasar\w*\b|\bkhtasir\w*\b",
        "tn": r"\blakhas\w*\b|\blakhes\w*\b|\bkhtasar\w*\b|\bbel ikhtisar\b|لخصلي|لخّصلي",
        "ar": r"لخص|لخّص|باختصار|اختصر|ملخص",
    },
    "repeter": {
        "fr": r"\brepet\w*\b|\bredis\b|\bencore une fois\b",
        "en": r"\brepeat\b|\bsay (it|that) again\b|\bonce more\b",
        "de": r"\bwiederhol\w*\b|\bnoch ?mal sagen\b",
        "tr": r"\btekrarla\w*\b|\btekrar soyle\w*\b",
        "ly": r"\b3idli\b|\b3id\b",
        "tn": r"\b3awed\w*\b|عاودلي|عاود",
        "ar": r"(^|\s)(أعد|اعد|كرر)(\s|$|ها|لي)",
    },
    "effacer": {
        "fr": r"(efface|supprime|vide|nettoie)\w*\s+(la |l |tout |toute |notre )?(conversation|discussion|historique|chat|tout)|nouvelle conversation",
        "en": r"\b(clear|delete|reset|erase)\s+(the\s+|this\s+)?(chat|conversation|history)\b|new conversation",
        "de": r"\blosch\w*\b.{0,12}\b(chat|verlauf|unterhaltung)\b|neue unterhaltung",
        "tr": r"\bsohbet\w* sil\w*\b|\bgecmisi sil\w*\b|yeni sohbet",
        "dz": r"\bamsa7\b.{0,6}\bmo7ad\w*",
        "ly": r"\bimsa7\b.{0,6}\bmo7ad\w*",
        "tn": r"\bfasakh\b.{0,6}\bmo7ad\w*|\bfasa5\b.{0,6}\bmo7ad\w*|فسخ المحادثة",
        "ar": r"امسح المحادثة|احذف المحادثة|مسح المحادثة",
    },
    "traduire": {
        "fr": r"\btradui\w*\b|\btraduction\b",
        "en": r"\btranslat\w*\b",
        "de": r"\bubersetz\w*\b",
        "tr": r"\bcevir\w*\b|\btercume\w*\b",
        "tn": r"\btarjem\w*\b|\bterjem\w*\b|\btarjim\w*\b|ترجملي",
        "ar": r"ترجم",
    },
}
_MOTIFS = {
    "corriger": r"(\bcorrige[rz]?\b|\bfixe[rz]?\b|\bcorrect\b|\bfix\b|\bkorrigiere\b|\bduzelt\b|صحح|صحّح|sa77a7|sa7a7)",
}
_COMPILES = {k: re.compile(v, re.I) for k, v in _MOTIFS.items()}
_COMPILES_LANGUE = {t: {l: re.compile(r, re.I) for l, r in d.items()} for t, d in _PAR_LANGUE.items()}


def _chercher(type_: str, norm: str, brut: str) -> tuple[bool, str | None]:
    if type_ in _COMPILES:
        return bool(_COMPILES[type_].search(norm) or _COMPILES[type_].search(brut)), None
    for lang, motif in _COMPILES_LANGUE[type_].items():
        if motif.search(norm) or motif.search(brut):
            return True, lang
    return False, None


@dataclass
class Commande:
    type: str
    texte: str | None = None      # texte explicite à traiter (« traduis : … », « corrige "…" »)
    cible: str | None = None      # langue cible (code des 8 langues) ou nom anglais d'une autre langue
    autre_langue: bool = False
    langue: str | None = None     # langue de la commande elle-même (« erkläre bitte » → "de")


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
        trouve, langue = _chercher(type_, norm, brut)
        if trouve:
            if type_ == "corriger" and not explicite and not court:
                return None
            if type_ == "pas_compris" and not court:
                return None
            if type_ in ("pas_compris", "resumer", "repeter") and _question_metier(norm):
                return None  # « explique-moi le COS », « résume la procédure d'acquisition » : vraie question AFI
            cible, autre = _cible(norm, brut) if type_ == "traduire" else (None, False)
            return Commande(type_, explicite if type_ in ("traduire", "corriger", "resumer") else None, cible, autre, langue)
    return None


_METIER = re.compile(r"\b(cos|cuf|lot|lots|zone|zones|terrain|procedure|acquisition|prix|cahier|dossier|document\w*|"
                     r"avantage\w*|incitation\w*|plot|land|grundstuck|arsa|ardh|gabes|sfax|sousse|bizerte|nabeul|"
                     r"monastir|tunis|kairouan|beja|jendouba|gafsa|medenine|tozeur|kasserine|zaghouan|mahdia|siliana|"
                     r"kef|kebili|tataouine|sidi bouzid|manouba|ariana|ben arous)\b|أرض|قطعة|منطقة|مقسم")


def _question_metier(norm: str) -> bool:
    return bool(_METIER.search(norm))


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
