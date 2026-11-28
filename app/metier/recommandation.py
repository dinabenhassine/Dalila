"""Recommandation de lots selon les facteurs du projet (« j'ai un projet agroalimentaire, proposez-moi un lot »).

Chaque lot disponible reçoit une note sur 100, calculée uniquement à partir des données de l'AFI :

| Facteur | Points | Donnée utilisée |
|---|---|---|
| Ce dont l'activité a besoin (eau, port, autoroute, gaz…) | 35 | distances `zone_commodites` |
| Voisinage : voisins d'activité compatible connue | 10 (conflit = lot écarté) | contours `lots_kml` + activités |
| Avantages de la zone de développement régional | 15 | groupe de la zone, règles d'incitation |
| Prix au m² | 15 | prix de la zone |
| Superficie demandée (ou taille courante 1 000–10 000 m²) | 20 | surface du lot |
| Services proches (banque, poste, santé) | 5 | `zone_services` |

Un lot dont un voisin a une activité incompatible avec le projet est écarté ; un lot hors budget aussi. Les raisons
affichées au visiteur sont exactement les facteurs qui ont fait monter la note : rien n'est inventé.
"""
from dataclasses import dataclass, field

from app.metier import outils
from app.metier.donnees import Lot, Zone, referentiel

# Besoins d'implantation par secteur (familles de `zone_commodites`), du plus important au moins important.
BESOINS = {
    "agroalimentaire": ["eau", "assainissement", "route_principale", "autoroute", "gaz"],
    "peche": ["port", "eau", "assainissement", "route_principale"],
    "textile": ["autoroute", "port", "aeroport", "electricite"],
    "chimie": ["gaz", "assainissement", "port", "autoroute"],
    "plastique": ["gaz", "electricite", "autoroute"],
    "recyclage": ["route_principale", "assainissement", "autoroute"],
    "logistique": ["autoroute", "port", "gare", "aeroport"],
    "mecanique": ["autoroute", "electricite", "port", "gare"],
    "pharmaceutique": ["eau", "assainissement", "aeroport", "autoroute"],
    "electronique": ["aeroport", "autoroute", "electricite"],
    "materiaux": ["route_principale", "autoroute", "gare", "electricite"],
    "bois": ["route_principale", "autoroute", "port"],
    "energie": ["electricite", "gaz", "route_principale"],
    "artisanat": ["route_principale", "aeroport"],
}
_DEFAUT = ["autoroute", "route_principale", "eau", "electricite"]
# Accès indispensable : une zone à plus de 50 km est écartée (sauf si aucune zone ne le permet).
ESSENTIELS = {"peche": "port"}
_SERVICES = ("bank", "poste", "clinique", "hospital")


@dataclass
class Recommandation:
    lot: Lot
    zone: Zone
    note: int
    raisons: list[tuple[str, dict]] = field(default_factory=list)  # (clé de gabarit, valeurs) — traduites à l'affichage


def _proximite(km: float | None) -> float:
    """1 à 2 km ou moins, 0 au-delà de 60 km ; présent sans distance connue : 0,5."""
    if km is None:
        return 0.5
    return max(0.0, min(1.0, 1 - (km - 2) / 58))


def recommander(secteur: str | None, gouvernorats: list[int], zones: list[int], surface: int | None,
                budget: float | None, commodite: str | None = None, limite: int = 4) -> list[Recommandation]:
    from app.metier import voisinage as vz
    secteur = (secteur or "").split("/")[-1] or None
    besoins = list(dict.fromkeys(([commodite] if commodite else []) + BESOINS.get(secteur or "", _DEFAUT)))
    cibles = [z for z in outils.zones_ciblees(gouvernorats, zones) if z.lots_disponibles]
    essentiel = commodite or ESSENTIELS.get(secteur or "")
    if essentiel:
        def km(z):
            d = z.commodites.get(essentiel, ("", None))[1]
            return 999 if d is None else d
        proches = [z for z in cibles if km(z) <= 50]
        cibles = proches or cibles
    if not cibles:
        return []
    prix = [z.prix_m2 for z in cibles if z.prix_m2]
    pmin, pmax = (min(prix), max(prix)) if prix else (0, 0)
    exclu_dr = False
    if secteur:
        try:
            from app.semantique.raisonnement import conseil_secteur
            exclu_dr = conseil_secteur(f"Secteur/{secteur}").exclu_dr
        except Exception:  # ontologie indisponible : le facteur DR reste compté
            exclu_dr = False

    candidats: list[Recommandation] = []
    for z in cibles:
        # --- facteurs de zone (identiques pour tous ses lots)
        poids = [1.0 / (i + 1) for i in range(len(besoins))]
        somme = 0.0
        raisons_zone: list[tuple[str, dict]] = []
        for (b, p) in zip(besoins, poids):
            if b in z.commodites:
                km = z.commodites[b][1]
                somme += p * _proximite(km)
                if km is not None and (km <= 10 or (b == essentiel and km <= 50)):
                    raisons_zone.append(("reco_proche", {"commodite": b, "km": km}))
        note_zone = 35 * somme / sum(poids)
        inc = outils.incitations_zone(z)
        if inc and not exclu_dr:
            note_zone += 15 if z.groupe == 2 else 10
            raisons_zone.append(("reco_dr", {"g": z.groupe, "p": inc["prime_investissement_pct"]}))
        if z.prix_m2 and pmax > pmin:
            part = 1 - (z.prix_m2 - pmin) / (pmax - pmin)
            note_zone += 15 * part
            if part >= 0.7:
                raisons_zone.append(("reco_prix", {"prix": z.prix_m2}))
        elif z.prix_m2:
            note_zone += 7.5
        services = [s for s in _SERVICES if z.services_proches.get(s, 99) <= 5]
        note_zone += 5 * len(services) / len(_SERVICES)

        for lot in z.lots_disponibles:
            if budget and z.prix_m2 and z.prix_m2 * lot.surface > budget:
                continue
            note = note_zone
            raisons = list(raisons_zone)
            if surface:
                ecart = abs(lot.surface - surface) / surface
                note += 20 * max(0.0, 1 - ecart)
                if ecart <= 0.25:
                    raisons.append(("reco_surface", {"surface": lot.surface}))
            elif 1000 <= lot.surface <= 10000:
                note += 12
            # --- voisinage : conflit = écarté ; voisins compatibles connus = bonus
            if secteur:
                lc = vz.lot(lot.id)
                if lc and lc.points:
                    secteurs_voisins = {v.secteur for v in vz.voisins(lc) if v.secteur}
                    if any(vz.incompatibles(secteur, s) for s in secteurs_voisins):
                        continue
                    if secteurs_voisins:
                        note += 10
                        raisons.append(("reco_voisins", {"secteurs": sorted(secteurs_voisins)}))
            ordre = {"reco_surface": 0, "reco_voisins": 1, "reco_dr": 2, "reco_proche": 3, "reco_prix": 4}
            raisons.sort(key=lambda r: ordre[r[0]])
            proches = sorted((r for r in raisons if r[0] == "reco_proche"),
                             key=lambda r: r[1]["commodite"] != essentiel)[:2]
            raisons = [r for r in raisons if r[0] != "reco_proche"][:3] + proches
            candidats.append(Recommandation(lot, z, round(note), raisons))

    candidats.sort(key=lambda r: (-r.note, r.zone.prix_m2 or 10**6))
    choisis, zones_vues = [], set()
    for r in candidats:  # diversité : un lot par zone, pour comparer plusieurs zones
        if r.zone.id in zones_vues:
            continue
        zones_vues.add(r.zone.id)
        choisis.append(r)
        if len(choisis) == limite:
            break
    if len(choisis) < limite:  # peu de zones (un seul gouvernorat) : jusqu'à 3 lots par zone
        par_zone = {r.zone.id: 1 for r in choisis}
        for r in candidats:
            if r not in choisis and par_zone.get(r.zone.id, 0) < 3:
                choisis.append(r)
                par_zone[r.zone.id] = par_zone.get(r.zone.id, 0) + 1
                if len(choisis) == limite:
                    break
        choisis.sort(key=lambda r: -r.note)
    return choisis


def besoins_du_secteur(secteur: str | None) -> list[str]:
    return BESOINS.get((secteur or "").split("/")[-1], _DEFAUT)


__all__ = ["recommander", "Recommandation", "besoins_du_secteur", "referentiel"]
