"""Référentiel des zones et des lots, chargé en mémoire au démarrage (rapidité : aucune requête par question).

Règles métier reprises de l'application Dalila existante (déduites de ses réponses dans chatbot_logs) :
- un lot est DISPONIBLE si LOT_ETAT = 1 et LOT_ETAPE = 1, dans une zone visible (zone_show = 1) ;
- le prix est zones.prixunitaire en DT/m² ; 0 ou vide -> « prix sur demande » ;
- zone_devReg = 1 -> zone de développement régional ; zone_type (1 ou 2) -> groupe d'incitations.
Confidentialité : le nom du promoteur (LOT_PROMOTEUR) n'est JAMAIS chargé.
"""
from dataclasses import dataclass, field
from functools import lru_cache

from app.db import fetch_all
from app.nlp.normalise import normalise
from app.referentiel import COMMODITES, GOUVERNORATS


@dataclass
class Lot:
    id: int
    zone_id: int
    numero: str
    surface: int  # m²


@dataclass
class Zone:
    id: int
    nom_fr: str
    nom_ar: str
    gouv_id: int
    surface_totale: int | None
    prix_m2: int | None
    dev_regional: bool
    groupe: int | None  # groupe de développement régional (1 ou 2)
    lat: float | None
    lng: float | None
    commodites: dict[str, tuple[str, float | None]] = field(default_factory=dict)  # famille -> (libellé, km)
    services_proches: dict[str, float] = field(default_factory=dict)  # catégorie -> distance min (km)
    documents: list[tuple[str, str, str]] = field(default_factory=list)  # (type, chemin, nom)
    lots_disponibles: list[Lot] = field(default_factory=list)

    @property
    def nom(self) -> str:
        return self.nom_fr.strip()

    @property
    def gouvernorat(self) -> str:
        return GOUVERNORATS.get(self.gouv_id, ("?", "?"))[0]

    @property
    def surface_disponible(self) -> int:
        return sum(l.surface for l in self.lots_disponibles)


class Referentiel:
    def __init__(self) -> None:
        self.zones: dict[int, Zone] = {}
        self.alias_zones: dict[str, int] = {}

    def charger(self) -> "Referentiel":
        for r in fetch_all(
            "SELECT code_zone, zone_libelle_francais, zone_libelle_arabe, gouv_id, zone_sup_total, prixunitaire, "
            "zone_devReg, zone_type, zone_lat, zone_long FROM zones WHERE zone_show = 1"
        ):
            prix = int(r["prixunitaire"]) if r["prixunitaire"] else None
            dev = bool(r["zone_devReg"])
            self.zones[int(r["code_zone"])] = Zone(
                id=int(r["code_zone"]), nom_fr=(r["zone_libelle_francais"] or "").strip(),
                nom_ar=(r["zone_libelle_arabe"] or "").strip(), gouv_id=int(r["gouv_id"] or 0),
                surface_totale=r["zone_sup_total"], prix_m2=prix, dev_regional=dev,
                groupe=int(r["zone_type"]) if dev and r["zone_type"] in (1, 2) else None,
                lat=_float(r["zone_lat"]), lng=_float(r["zone_long"]),
            )
        for r in fetch_all("SELECT code_zone, com_id, zc_libelle_francais, zc_distance FROM zone_commodites"):
            z = self.zones.get(int(r["code_zone"]))
            fam = COMMODITES.get(int(r["com_id"]))
            if z and fam:
                dist = float(r["zc_distance"]) if r["zc_distance"] is not None else None
                z.commodites[fam] = ((r["zc_libelle_francais"] or "").strip(), dist)
        for r in fetch_all("SELECT code_zone, categorie, MIN(distance_km) AS d FROM zone_services GROUP BY code_zone, categorie"):
            z = self.zones.get(int(r["code_zone"]))
            if z and r["d"] is not None:
                z.services_proches[r["categorie"]] = float(r["d"])
        for r in fetch_all("SELECT zone_id, type, fichier, nom_original FROM zone_documents"):
            z = self.zones.get(int(r["zone_id"]))
            if z:
                z.documents.append((r["type"], r["fichier"], r["nom_original"] or r["type"]))
        for r in fetch_all(
            "SELECT LOT_ID, ZONE_ID, LOT_NUM, LOT_SUP_LOTIS FROM lots WHERE LOT_ETAT = 1 AND LOT_ETAPE = 1 AND LOT_SUP_LOTIS > 0"
        ):
            try:
                z = self.zones.get(int(r["ZONE_ID"]))
            except ValueError:
                continue
            if z:
                z.lots_disponibles.append(Lot(int(r["LOT_ID"]), z.id, str(r["LOT_NUM"]), int(r["LOT_SUP_LOTIS"])))
        for z in self.zones.values():
            for nom in (z.nom_fr, z.nom_ar):
                n = normalise(nom)
                if len(n) >= 4:
                    self.alias_zones[n] = z.id
        return self

    def zones_du_gouvernorat(self, gouv_id: int) -> list[Zone]:
        return [z for z in self.zones.values() if z.gouv_id == gouv_id]

    def trouver_zones(self, texte_normalise: str) -> list[int]:
        """Zones citées par leur nom (« korba », « thyna », « القيروان 2 »…)."""
        t = f" {texte_normalise} "
        trouvees = [zid for alias, zid in sorted(self.alias_zones.items(), key=lambda a: -len(a[0])) if f" {alias} " in t]
        return list(dict.fromkeys(trouvees))


def _float(v) -> float | None:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


@lru_cache
def referentiel() -> Referentiel:
    return Referentiel().charger()
