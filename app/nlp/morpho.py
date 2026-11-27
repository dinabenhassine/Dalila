"""Morphologie légère pour les langues latines à suffixes (turc, allemand) et tolérance aux fautes de frappe.

Pourquoi : le lexique compare des mots entiers. Or le turc colle les suffixes au mot
(« arazi » → « arazileri », « Sfax » → « Sfaxta », « liman » → « limanın yakınında ») et l'allemand
fléchit et compose (« Grundstück » → « Grundstücke », « Textil » + « Fabrik » → « Textilfabrik »).
Un mot fléchi ou composé n'était donc pas reconnu : la question tombait en « connaissance ».

Méthode (déterministe, < 1 ms) : on réduit chaque mot du texte ET chaque forme du lexique à une racine
avec le même algorithme, puis on compare les racines. Les deux côtés étant réduits pareillement,
la racine n'a pas besoin d'être linguistiquement exacte, seulement cohérente.
Le texte doit être normalisé (minuscules, ı→i, ş→s, ğ→g, ç→c, ö→o, ü→u, ä→a).
"""
from functools import lru_cache

# Suffixes turcs (forme normalisée), du plus long au plus court : pluriel, possessif, cas, -ki, -lik, -li.
_TR_SUFFIXES = sorted({
    "lerinden", "larindan", "lerinde", "larinda", "lerine", "larina", "lerini", "larini", "lerin", "larin", "leri", "lari",
    "ler", "lar", "sinden", "sindan", "sinde", "sinda", "sine", "sina", "sini", "sinin", "sinin", "nin", "nun",
    "ndaki", "ndeki", "daki", "deki", "taki", "teki", "nden", "ndan", "nde", "nda", "den", "dan", "ten", "tan",
    "de", "da", "te", "ta", "yla", "yle", "lik", "luk", "li", "lu", "si", "su", "in", "un", "yi", "yu", "ya", "ye",
    "na", "ne", "ni", "nu", "im", "um", "imiz", "iniz", "i", "u", "a", "e", "m",
}, key=len, reverse=True)

# Flexions allemandes courantes (forme normalisée, umlauts déjà retirés).
_DE_SUFFIXES = ["ungen", "sten", "ern", "en", "er", "es", "st", "e", "n", "s"]
_DE_LIAISONS = ("s", "es", "n", "en", "")  # « Steuer|vorteile », « Industrie|grundstuck », « Arbeit|s|visum »


def racine_tr(mot: str, min_len: int = 4) -> str:
    """« arazileri » → « araz », « sfaxta » → « sfax », « havalimanina » → « havaliman »."""
    if not mot.isalpha() or len(mot) <= min_len:
        return mot
    for _ in range(3):
        for suf in _TR_SUFFIXES:
            if mot.endswith(suf) and len(mot) - len(suf) >= min_len:
                mot = mot[: -len(suf)]
                break
        else:
            break
    return mot


def racine_de(mot: str, min_len: int = 4) -> str:
    """« grundstucke » → « grundstuck », « flughafens » → « flughaf » (même résultat pour « flughafen »)."""
    if not mot.isalpha() or len(mot) <= min_len:
        return mot
    for _ in range(2):
        for suf in _DE_SUFFIXES:
            if mot.endswith(suf) and len(mot) - len(suf) >= min_len:
                mot = mot[: -len(suf)]
                break
        else:
            break
    return mot


RACINES = {"tr": racine_tr, "de": racine_de}


def decomposer_de(mot: str, connus: frozenset[str]) -> list[str]:
    """Coupe un mot composé allemand en deux mots du lexique : « textilfabrik » → [« textil », « fabrik »]."""
    if len(mot) < 8 or not mot.isalpha():
        return [mot]
    for i in range(len(mot) - 4, 3, -1):
        tete, queue = mot[:i], mot[i:]
        if racine_de(queue) not in connus and queue not in connus:
            continue
        for liaison in _DE_LIAISONS:
            if liaison and not tete.endswith(liaison):
                continue
            t = tete[: -len(liaison)] if liaison else tete
            if len(t) >= 4 and (t in connus or racine_de(t) in connus):
                return [t, queue]
    return [mot]


def texte_racines(texte_normalise: str, lang: str, connus: frozenset[str] = frozenset()) -> str:
    racine = RACINES[lang]
    mots: list[str] = []
    for t in texte_normalise.split():
        parts = decomposer_de(t, connus) if lang == "de" else [t]
        mots.extend(racine(p) for p in parts)
    return " ".join(mots)


# ---------------------------------------------------------------------------
# Fautes de frappe : distance d'édition bornée (1 faute pour 6 à 8 lettres, 2 au-delà)
# ---------------------------------------------------------------------------
def distance_bornee(a: str, b: str, maxi: int) -> int:
    """Distance de Damerau-Levenshtein (transpositions comprises), arrêtée dès qu'elle dépasse `maxi`."""
    if abs(len(a) - len(b)) > maxi:
        return maxi + 1
    prev2: list[int] | None = None
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i] + [0] * len(b)
        for j, cb in enumerate(b, 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb))
            if prev2 is not None and i > 1 and j > 1 and ca == b[j - 2] and a[i - 2] == cb:
                cur[j] = min(cur[j], prev2[j - 2] + 1)
        if min(cur) > maxi:
            return maxi + 1
        prev2, prev = prev, cur
    return prev[-1]


def tolerance(mot: str) -> int:
    if any("\u0600" <= c <= "\u06ff" for c in mot):  # lettres arabes : mots plus courts (pas de voyelles écrites)
        return 0 if len(mot) < 5 else 1 if len(mot) <= 7 else 2
    return 0 if len(mot) < 6 else 1 if len(mot) <= 8 else 2


def _valide(mot: str) -> bool:
    """Mot corrigeable : lettres (latines ou arabes), ou arabizi (lettres + chiffres 2 3 5 7 9), jamais un nombre."""
    return mot.isalnum() and not mot.isdigit() and any(c.isalpha() for c in mot)


@lru_cache(maxsize=4096)
def corriger(mot: str, vocabulaire: frozenset[str]) -> str | None:
    """Mot du vocabulaire le plus proche de `mot` (faute de frappe), ou None. Exige que la 1re lettre soit juste."""
    maxi = tolerance(mot)
    if not maxi or mot in vocabulaire or not _valide(mot):
        return None
    candidats: list[tuple[int, int, str]] = []  # (distance, -préfixe commun, mot)
    for v in vocabulaire:
        if v[0] != mot[0] or abs(len(v) - len(mot)) > maxi or len(v) < 4:
            continue
        d = distance_bornee(mot, v, maxi)
        if d <= maxi:
            prefixe = next((i for i, (x, y) in enumerate(zip(mot, v)) if x != y), min(len(mot), len(v)))
            candidats.append((d, -prefixe, v))
    if not candidats:
        return None
    candidats.sort()
    # Égalité parfaite entre deux mots : on ne devine pas.
    if len(candidats) > 1 and candidats[0][:2] == candidats[1][:2]:
        return None
    return candidats[0][2]
