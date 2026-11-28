"""Outils métier de l'agent (module traitement) : calculs faits sur les données de l'AFI, jamais par l'IA."""
from dataclasses import dataclass

from app.metier.donnees import Lot, Zone, referentiel
from app.metier.recherche_texte import Doc, index_cahiers, index_connaissances, index_sources, tokens
from app.metier.regles import INCITATIONS_DR


@dataclass
class ResultatLot:
    lot: Lot
    zone: Zone
    ecart: float  # écart relatif à la superficie demandée


def zones_ciblees(gouvernorats: list[int], zones: list[int]) -> list[Zone]:
    ref = referentiel()
    if zones:
        return [ref.zones[z] for z in zones if z in ref.zones]
    if gouvernorats:
        return [z for g in gouvernorats for z in ref.zones_du_gouvernorat(g)]
    return list(ref.zones.values())


def rechercher_lots(gouvernorats: list[int], zones: list[int], surface: int | None, budget: float | None = None,
                    commodite: str | None = None, moins_cher: bool = False, limite: int = 5) -> tuple[list[ResultatLot], bool]:
    """Lots disponibles adaptés. Renvoie (résultats, correspondance_exacte)."""
    cibles = zones_ciblees(gouvernorats, zones)
    if commodite:
        avec = [z for z in cibles if z.commodites.get(commodite, ("", None))[1] is not None]
        cibles = sorted(avec, key=lambda z: z.commodites[commodite][1])[:8] or cibles
    res = []
    for z in cibles:
        for lot in z.lots_disponibles:
            if budget and z.prix_m2 and z.prix_m2 * lot.surface > budget:
                continue
            ecart = abs(lot.surface - surface) / surface if surface else 0.0
            res.append(ResultatLot(lot, z, ecart))
    if surface:
        res.sort(key=lambda r: (r.ecart, r.zone.prix_m2 or 10**6))
    else:
        res.sort(key=lambda r: (r.zone.prix_m2 or 10**6, -r.lot.surface))
    if moins_cher:
        res = sorted(res[: limite * 4], key=lambda r: (r.zone.prix_m2 or 10**6) * r.lot.surface)
    # Diversité : au plus 2 lots par zone, pour comparer plusieurs zones.
    choisis, par_zone = [], {}
    for r in res:
        if par_zone.get(r.zone.id, 0) < 2:
            choisis.append(r)
            par_zone[r.zone.id] = par_zone.get(r.zone.id, 0) + 1
        if len(choisis) == limite:
            break
    exacte = bool(choisis) and (not surface or choisis[0].ecart <= 0.25)
    return choisis, exacte


def zones_proches(commodite: str, gouvernorats: list[int], limite: int = 5) -> list[tuple[Zone, str, float]]:
    cibles = zones_ciblees(gouvernorats, [])
    res = [(z, *z.commodites[commodite]) for z in cibles
           if commodite in z.commodites and z.commodites[commodite][1] is not None]
    # Les zones qui ont des lots disponibles d'abord : une zone pleine n'aide pas l'investisseur.
    res.sort(key=lambda x: (not x[0].lots_disponibles, x[2]))
    return res[:limite]


def incitations_zone(zone: Zone) -> dict | None:
    return INCITATIONS_DR.get(zone.groupe) if zone.dev_regional and zone.groupe else None


def articles_cahier(zone_id: int, requete: str, k: int = 2) -> list[tuple[float, Doc]]:
    res, vus = [], set()
    for score, doc in index_cahiers().chercher(requete, k * 3, filtre=lambda d: d.meta["zone_id"] == zone_id):
        cle = " ".join(doc.texte.split())[:300]
        if cle not in vus:  # même article répété pour plusieurs sous-zones (A, B…) : une seule fois
            vus.add(cle)
            res.append((score, doc))
        if len(res) == k:
            break
    return res


def _departager_rrf(res: list[tuple[float, Doc]], requete: str, corpus: str) -> list[tuple[float, Doc]]:
    """Deux fiches presque à égalité par les mots-clés (écart < 10 %) : on les départage par le sens, en fusionnant les
    deux classements (Reciprocal Rank Fusion, k = 60). Le score BM25 reste celui de la fiche : les seuils ne bougent pas."""
    if len(res) < 2 or res[1][0] < 0.9 * res[0][0]:
        return res
    try:
        from app.semantique import sens
        docs_fn = {"connaissances": lambda: index_connaissances().docs}[corpus]
        par_sens = sens.index(corpus, docs_fn).chercher(requete, 5)
    except Exception:  # modèle de sens indisponible : classement par mots-clés
        return res
    rang_sens = {d.id: i for i, (_, d) in enumerate(par_sens)}
    fusion = {d.id: 1 / (60 + i) + (1 / (60 + rang_sens[d.id]) if d.id in rang_sens else 0) for i, (_, d) in enumerate(res)}
    return sorted(res, key=lambda x: -fusion[x[1].id])


def chercher_connaissance(requete: str, couverture_min: float = 0.5) -> tuple[float, Doc] | None:
    """Meilleure connaissance validée, si elle couvre assez la question (évite les faux amis)."""
    res = _departager_rrf(index_connaissances().chercher(requete, 3), requete, "connaissances")
    return _meilleur(res, requete, couverture_min, score_min=4.0)


def chercher_source(requete: str, couverture_min: float = 0.6) -> tuple[float, Doc] | None:
    return _meilleur(index_sources().chercher(requete, 3), requete, couverture_min, score_min=6.0)


def chercher_par_le_sens(question: str, corpus: str, filtre=None) -> tuple[float, Doc] | None:
    """BF17 : recherche par similarité sémantique (toutes langues), au-dessus d'un seuil calibré."""
    from app.config import get_settings
    from app.semantique import sens
    sources = {"connaissances": (lambda: index_connaissances().docs, get_settings().seuil_sens_connaissance),
               "sources": (lambda: index_sources().docs, get_settings().seuil_sens_source),
               "cahiers": (lambda: index_cahiers().docs, get_settings().seuil_sens_connaissance)}
    docs_fn, seuil = sources[corpus]
    res = sens.index(corpus, docs_fn).chercher(question, 1, filtre=filtre)
    return res[0] if res and res[0][0] >= seuil else None


def _meilleur(res, requete: str, couverture_min: float, score_min: float):
    if not res:
        return None
    score, doc = res[0]
    q = set(tokens(requete))
    if not q:
        return None
    d = set(tokens(doc.titre + " " + doc.texte))
    couverture = len(q & d) / len(q)
    return (score, doc) if score >= score_min and couverture >= couverture_min else None


def connaissance(cid: int) -> Doc | None:
    return next((d for d in index_connaissances().docs if d.meta["connaissance_id"] == cid), None)
