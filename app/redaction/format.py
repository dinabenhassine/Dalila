"""Adaptation de la forme d'une réponse à la demande du visiteur (« sous forme de tableau », « résume », « en bref »).

Le fond ne change pas : mêmes étapes, mêmes chiffres, même source ; seule la présentation s'adapte.
"""
from __future__ import annotations

import re
import unicodedata


def _plat(s: str) -> str:
    s = s.replace("’", "'").lower()
    s = "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn" or "؀" <= c <= "ۿ")
    return unicodedata.normalize("NFC", s)


def format_demande(texte: str) -> str | None:
    """« tableau » | « court » | « detaille » | None, d'après la question du visiteur (toutes langues)."""
    p = _plat(texte)
    if re.search(r"tableau|\btable\b|جدول|\bt(a|e)bl", p):
        return "tableau"
    if re.search(r"resume|en bref|plus court|\bcourt\b|synthetique|\bbref\b|ملخص|باختصار|\bshort\b|summary|briefly|kurz|"
                 r"ozet|özet|bel 9sir|b9sar", p):
        return "court"
    if re.search(r"detaill|en detail|بالتفصيل|in detail|ausfuhrlich|detayl", p):
        return "detaille"
    return None

_ETAPE = re.compile(r"^\s*(?:(\d{1,2})[).\-]|([-•]))\s+(.+)$")
_INLINE = re.compile(r"(?:(?<=\s)|^)(\d{1,2})\)\s+")


def _deplier(texte: str) -> str:
    """« 1) A. 2) B. 3) C. » sur une seule ligne → une étape par ligne."""
    sortie = []
    for l in texte.split("\n"):
        if len(_INLINE.findall(l)) >= 2:
            morceaux = _INLINE.split(l)
            if morceaux[0].strip():
                sortie.append(morceaux[0].strip())
            for k in range(1, len(morceaux) - 1, 2):
                sortie.append(f"{morceaux[k]}) {morceaux[k + 1].strip()}")
        else:
            sortie.append(l)
    return "\n".join(sortie)


def _blocs(lignes: list[str]) -> list[list[tuple[int, str, str]]]:
    """Blocs de lignes consécutives « 1) … » / « - … » : [(index, repère, texte)]."""
    blocs, courant = [], []
    for i, l in enumerate(lignes):
        m = _ETAPE.match(l)
        if m and not l.lstrip().startswith("[["):
            courant.append((i, m.group(1) or m.group(2), m.group(3).strip()))
        else:
            if courant:
                blocs.append(courant)
            courant = []
    if courant:
        blocs.append(courant)
    return blocs


def _cellules(texte: str) -> tuple[str, str]:
    for sep in (" : ", " — ", ": ", ", "):
        if sep in texte and texte.index(sep) < 80:
            a, b = texte.split(sep, 1)
            return a.strip(" *"), b.strip()
    return texte, ""


def en_tableau(message: str) -> str:
    lignes = _deplier(message).split("\n")
    if any(l.lstrip().startswith("|") for l in lignes):
        return message  # déjà un tableau
    blocs = [b for b in _blocs(lignes) if len(b) >= 2]
    if not blocs:
        return message
    remplace = {}
    for b in blocs:
        tab = ["| # | Étape | Détail |", "|---|---|---|"]
        for k, (_, rep, t) in enumerate(b, 1):
            a, d = _cellules(t)
            tab.append(f"| {rep if rep.isdigit() else k} | {a.replace('|', '/')} | {d.replace('|', '/')} |")
        remplace[b[0][0]] = tab
        for i, _, _ in b[1:]:
            remplace[i] = []
    sortie = []
    for i, l in enumerate(lignes):
        sortie += remplace.get(i, [l])
    return "\n".join(sortie)


def en_bref(message: str) -> str:
    lignes = _deplier(message).split("\n")
    blocs = _blocs(lignes)
    if not any(len(b) >= 2 for b in blocs):
        return message
    idx = {i: (rep, t) for b in blocs for i, rep, t in b}
    premier = min(idx)
    garde = []
    for i, l in enumerate(lignes):
        if i in idx:
            rep, t = idx[i]
            court = re.split(r"(?<=[.;])\s|\s:\s|\s—\s|,\s", t, maxsplit=1)[0]
            if len(court) < 15:  # « Puis : piquetage… » : le titre seul ne dit rien, on garde le début du détail
                court = re.split(r"(?<=[.;])\s", t, maxsplit=1)[0]
            garde.append(f"{rep + '.' if rep.isdigit() else '-'} {court[:110]}")
        elif l.startswith("[[") or l.startswith("(") or not l.strip() or (i < premier and len(l) < 160):
            garde.append(l)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(garde)).strip()


def adapter(message: str, question: str) -> str:
    fmt = format_demande(question)
    try:
        if fmt == "tableau":
            return en_tableau(message)
        if fmt == "court":
            return en_bref(message)
    except Exception:  # la mise en forme ne doit jamais empêcher la réponse
        return message
    return message
