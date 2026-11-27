"""Voisinage d'un lot (phase 5, diapositive 8) : activité des lots voisins et compatibilité avec le projet du visiteur.

- Voisins : lots de la même zone dont le contour (`lots_kml`) touche ou frôle celui du lot (moins de 25 m entre
  sommets), à défaut les 4 lots les plus proches.
- Activité d'un voisin : déduite du texte `LOT_PROJET` (classé par secteur), JAMAIS le nom du promoteur ni le numéro
  de dossier (confidentialité). Beaucoup de lots n'ont pas d'activité renseignée : on le dit.
- Règles de compatibilité : une activité sensible (agroalimentaire, pharmaceutique, produits de la mer) ne doit pas
  être voisine d'une activité polluante (chimie, recyclage, matériaux de construction), dans un sens comme dans l'autre.
- Conseil : confirmer, déconseiller avec la raison, ou proposer un autre lot disponible sans voisin incompatible.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from functools import lru_cache

from app.db import fetch_all
from app.nlp.normalise import normalise

SENSIBLES = {"agroalimentaire", "pharmaceutique", "peche"}
POLLUANTS = {"chimie", "recyclage", "materiaux"}

# Activités fréquentes des lots de l'AFI (texte LOT_PROJET, souvent en arabe) -> secteur.
_MOTS_SECTEURS: dict[str, list[str]] = {
    "agroalimentaire": ["تمور", "التمور", "غذائي", "غذائيه", "الغذائيه", "كاكاو", "الكاكاو", "شكلاطه", "الشكلاطه",
                        "حلويات", "الحلويات", "الحلوي", "بسكويت", "البسكويت", "القمح", "علف", "العلف", "الاعلاف",
                        "مذبح", "دواجن", "الزراعيه", "الفلاحيه", "عجين", "مطحنه", "حليب", "مصبرات", "زيت الزيتون",
                        "chocolat", "biscuit", "aliment", "alimentaire", "dattes", "conserve"],
    "peche": ["جنبري", "الجنبري", "منتوجات البحر", "سمك", "اسماك", "الاسماك", "crevette", "crevettes", "poisson"],
    "chimie": ["soude", "chlore", "مواد التنظيف", "التنظيف", "مبيدات", "المبيدات", "الدهن", "دهن", "منظفات",
               "كيميائيه", "chimique", "peinture", "detergent"],
    "materiaux": ["خرسان", "خرسانيه", "الخرساني", "البلوك", "الكلنكر", "اسمنت", "الاسمنت", "اجر", "الاجر", "رخام",
                  "جبس", "beton", "ciment", "brique", "marbre", "carrelage"],
    "plastique": ["المطاط", "مطاط", "بلاستيك", "البلاستيكيه", "caoutchouc", "plastique"],
    "recyclage": ["مخلفات", "تثمين", "رسكلة", "الرسكله", "وقود حيوي", "recyclage", "dechets", "valorisation"],
    "logistique": ["خزن", "مستودع", "توزيع", "تبريد", "entrepot", "stockage", "frigorifique"],
    "mecanique": ["الحداده", "حداده", "ميكانيك", "معادن", "mecanique", "metallique", "chaudronnerie"],
    "pharmaceutique": ["المستلزمات الطبيه", "طبيه", "ادويه", "pharmaceutique", "medical"],
    "electronique": ["معدات اعلاميه", "الكترون", "electronique", "cablage"],
    "textile": ["خياطه", "اغلفه مقاعد", "نسيج", "ملابس", "textile", "confection"],
}
_PAS_UNE_ACTIVITE = re.compile(r"لجنه السماع|اسقاط حق|^توسعه$|محلات صناعيه|محلات صتاعيه|فضاءات صناعيه|مركز ?حياتي")


def secteur_du_projet(texte: str | None) -> str | None:
    """Secteur d'une activité décrite en texte libre (arabe ou français), ou None si inconnue."""
    if not texte or not texte.strip():
        return None
    n = normalise(texte)
    if _PAS_UNE_ACTIVITE.search(n):
        return None
    for secteur, mots in _MOTS_SECTEURS.items():
        for m in mots:
            if normalise(m) in n:
                return secteur
    from app.nlp.lexique import concepts
    s = [k.split("/")[1] for k in concepts(n) if k.startswith("Secteur/")]
    return s[0] if s else None


@dataclass
class LotCarte:
    lot_id: int
    zone_id: int
    numero: str
    etat: int
    surface: int
    secteur: str | None
    points: list[tuple[float, float]] = field(default_factory=list)  # (lng, lat)

    @property
    def centre(self) -> tuple[float, float] | None:
        if not self.points:
            return None
        return (sum(p[0] for p in self.points) / len(self.points), sum(p[1] for p in self.points) / len(self.points))


def _entier(v) -> int | None:
    """Identifiants parfois saisis avec des lettres (« 932107X ») : ignorés plutôt que de faire échouer le chargement."""
    try:
        return int(str(v).strip())
    except (TypeError, ValueError):
        return None


def _metres(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat = math.radians((a[1] + b[1]) / 2)
    return math.hypot((a[0] - b[0]) * 111_320 * math.cos(lat), (a[1] - b[1]) * 110_540)


@lru_cache
def _lots_par_zone() -> dict[int, list[LotCarte]]:
    formes: dict[tuple[int, str], list[tuple[float, float]]] = {}
    for r in fetch_all("SELECT ZONE_ID, LOT_NUM, LOT_COORDINATES FROM lots_kml"):
        pts = []
        for triplet in str(r["LOT_COORDINATES"] or "").split():
            parts = triplet.split(",")
            if len(parts) >= 2:
                try:
                    pts.append((float(parts[0]), float(parts[1])))
                except ValueError:
                    continue
        z = _entier(r["ZONE_ID"])
        if pts and z is not None:
            formes[(z, str(r["LOT_NUM"]).strip())] = pts
    out: dict[int, list[LotCarte]] = {}
    for r in fetch_all("SELECT LOT_ID, ZONE_ID, LOT_NUM, LOT_ETAT, LOT_SUP_LOTIS, LOT_PROJET FROM lots"):
        z, lid = _entier(r["ZONE_ID"]), _entier(r["LOT_ID"])
        if z is None or lid is None:
            continue
        num = str(r["LOT_NUM"]).strip()
        out.setdefault(z, []).append(LotCarte(lid, z, num, _entier(r["LOT_ETAT"]) or 0, _entier(r["LOT_SUP_LOTIS"]) or 0,
                                              secteur_du_projet(r["LOT_PROJET"]), formes.get((z, num), [])))
    return out


def lot(lot_id: int) -> LotCarte | None:
    for lots in _lots_par_zone().values():
        for l in lots:
            if l.lot_id == lot_id:
                return l
    return None


def lot_par_numero(zone_id: int, numero: str) -> LotCarte | None:
    return next((l for l in _lots_par_zone().get(zone_id, []) if l.numero == str(numero).strip()), None)


def voisins(cible: LotCarte, seuil_m: float = 25.0, k: int = 4) -> list[LotCarte]:
    autres = [l for l in _lots_par_zone().get(cible.zone_id, []) if l.lot_id != cible.lot_id and l.points]
    if not cible.points or not autres:
        return []
    proches = [l for l in autres
               if min(_metres(p, q) for p in cible.points for q in l.points) <= seuil_m]
    if proches:
        return proches
    c = cible.centre
    return sorted(autres, key=lambda l: _metres(c, l.centre))[:k]


@dataclass
class Avis:
    cible: LotCarte
    voisins: list[LotCarte]
    secteurs_voisins: dict[str, int]
    inconnus: int
    conflits: list[str]          # secteurs voisins incompatibles avec le projet
    verdict: str                 # compatible | deconseille | inconnu
    alternative: LotCarte | None = None


def incompatibles(a: str | None, b: str | None) -> bool:
    return bool(a and b and ((a in SENSIBLES and b in POLLUANTS) or (a in POLLUANTS and b in SENSIBLES)))


def evaluer(cible: LotCarte, secteur_projet: str | None, lots_disponibles: set[int] | None = None) -> Avis:
    vs = voisins(cible)
    secteurs: dict[str, int] = {}
    for v in vs:
        if v.secteur:
            secteurs[v.secteur] = secteurs.get(v.secteur, 0) + 1
    inconnus = sum(1 for v in vs if not v.secteur)
    conflits = sorted({s for s in secteurs if incompatibles(secteur_projet, s)})
    if conflits:
        verdict = "deconseille"
    elif secteur_projet and secteurs:
        verdict = "compatible"
    else:
        verdict = "inconnu"
    alternative = None
    if conflits and lots_disponibles:
        # Autre lot disponible de la même zone sans voisin incompatible : d'abord un lot dont les voisins ont une
        # activité connue (compatibilité vérifiée), sinon le plus proche en surface sans conflit connu.
        repli = None
        for l in sorted(_lots_par_zone().get(cible.zone_id, []), key=lambda x: abs(x.surface - cible.surface)):
            if l.lot_id != cible.lot_id and l.lot_id in lots_disponibles and l.points:
                vl = voisins(l)
                if any(incompatibles(secteur_projet, v.secteur) for v in vl):
                    continue
                if any(v.secteur for v in vl):
                    alternative = l
                    break
                repli = repli or l
        alternative = alternative or repli
    return Avis(cible, vs, secteurs, inconnus, conflits, verdict, alternative)
