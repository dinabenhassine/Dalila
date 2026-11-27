"""Garde-fous d'exactitude (BF5, BNF1, BNF14).

1. `proteger` remplace chiffres, balises [[…]] et liens par des jetons ⟦n⟧ avant tout passage par un moteur d'IA ;
   `restaurer` les remet et échoue si un jeton a disparu, a été dupliqué ou inventé.
2. `chiffres_inventes` vérifie qu'une réponse ne contient aucun nombre absent des faits fournis.
"""
import re

_JETON = re.compile(r"⟦(\d+)⟧")
_PROTEGE = re.compile(
    r"\[\[[^\]]+\]\]"                         # balises [[ZONE:…]], [[LOT:…]], [[CHOIX:…]], [[PDF:…]]
    r"|https?://\S+|www\.\S+"                 # liens
    r"|\+?\d[\d  .,/:%-]*\d%?|\d"        # nombres, dates, téléphones, pourcentages
)
_NOMBRES = re.compile(r"\d+(?:[  .,]\d{3})*(?:[.,]\d+)?")


class AlterationDetectee(ValueError):
    pass


def proteger(texte: str) -> tuple[str, list[str]]:
    elements: list[str] = []

    def _sub(m: re.Match) -> str:
        elements.append(m.group(0))
        return f"⟦{len(elements) - 1}⟧"

    return _PROTEGE.sub(_sub, texte), elements


def restaurer(texte: str, elements: list[str]) -> str:
    vus = [int(i) for i in _JETON.findall(texte)]
    if sorted(vus) != list(range(len(elements))):
        raise AlterationDetectee(f"jetons attendus {len(elements)}, trouvés {sorted(vus)}")
    return _JETON.sub(lambda m: elements[int(m.group(1))], texte)


def _canon(n: str) -> str:
    s = n.replace(" ", "").replace(" ", "")
    # « 3.000 » / « 3,000 » = 3000 ; « 0,50 » = 0.5
    if re.fullmatch(r"\d{1,3}([.,]\d{3})+", s):
        s = re.sub(r"[.,]", "", s)
    s = s.replace(",", ".")
    try:
        f = float(s)
        return str(int(f)) if f.is_integer() else str(f)
    except ValueError:
        return s


def nombres(texte: str) -> set[str]:
    sans_balises = re.sub(r"\[\[(?:ZONE|LOT|PDF):[^\]]*\]\]", " ", texte)  # identifiants techniques exclus
    return {_canon(n) for n in _NOMBRES.findall(sans_balises)}


def chiffres_inventes(reponse: str, faits: str) -> set[str]:
    """Nombres présents dans la réponse mais absents des faits (doit être vide)."""
    return nombres(reponse) - nombres(faits)
