"""Ontologie du domaine de l'AFI en OWL 2 / RDF, interrogée en SPARQL 1.1 (BF16, BF20, BNF19).

Neuf familles de concepts (cahier des charges §IV.5) : Lieu, Lot, Secteur d'activité, Commodité, Démarche,
Incitation, Organisme, Projet, Service de l'AFI.

Le graphe est construit à partir de trois sources, pour rester aligné avec ce que l'agent comprend et dit :
- le lexique multilingue (app/nlp/lexique.py)       -> concepts et synonymes (rdfs:label avec balise de langue) ;
- les règles sourcées (app/metier/regles.py)        -> incitations, organismes, exclusions, secteurs prioritaires ;
- la base de l'AFI (référentiel en mémoire)         -> gouvernorats, zones, lots, commodités, cahiers des charges.
Les prix, statuts et disponibilités restent lus dans la base : le graphe ne garde que le lien vers le lot (idBase).
"""
import re
from datetime import date
from functools import lru_cache
from pathlib import Path

from rdflib import OWL, RDF, RDFS, SKOS, XSD, BNode, Graph, Literal, Namespace, URIRef
from rdflib.collection import Collection

from app.metier import regles
from app.metier.donnees import referentiel
from app.metier.recherche_texte import zones_avec_cahier
from app.nlp.lexique import CONCEPTS, GOUV_FORMES
from app.redaction.textes import SERVICES_NOMS
from app.referentiel import GOUVERNORATS

AFI = Namespace("https://www.afi.nat.tn/ontologie#")
FICHIER_TTL = Path("data/ontologie.ttl")

FAMILLES = {
    "Lieu": "Lieu", "Lot": "Lot", "SecteurActivite": "Secteur d'activité", "Commodite": "Commodité et proximité",
    "Demarche": "Démarche", "Incitation": "Incitation", "Organisme": "Organisme", "Projet": "Projet",
    "ServiceAFI": "Service de l'AFI",
}

# Libellés préférés (skos:prefLabel) des secteurs, pour l'affichage.
NOMS_SECTEURS = {
    "peche": {"fr": "pêche et produits de la mer", "en": "fishing and seafood", "de": "Fischerei", "tr": "balıkçılık",
              "ar": "الصيد البحري"},
    "agroalimentaire": {"fr": "agroalimentaire", "en": "food processing", "de": "Lebensmittelindustrie", "tr": "gıda",
                        "ar": "الصناعات الغذائية"},
    "textile": {"fr": "textile et habillement", "en": "textiles and clothing", "de": "Textil und Bekleidung",
                "tr": "tekstil ve giyim", "ar": "النسيج والملابس"},
    "mecanique": {"fr": "mécanique et métallurgie", "en": "mechanical and metal industries", "de": "Mechanik und Metall",
                  "tr": "makine ve metal", "ar": "الصناعات الميكانيكية والمعدنية"},
    "plastique": {"fr": "plasturgie", "en": "plastics", "de": "Kunststoff", "tr": "plastik", "ar": "البلاستيك"},
    "electronique": {"fr": "électrique et électronique", "en": "electrical and electronics", "de": "Elektro und Elektronik",
                     "tr": "elektrik ve elektronik", "ar": "الصناعات الكهربائية والإلكترونية"},
    "chimie": {"fr": "chimie", "en": "chemicals", "de": "Chemie", "tr": "kimya", "ar": "الكيمياء"},
    "pharmaceutique": {"fr": "industrie pharmaceutique", "en": "pharmaceuticals", "de": "Pharmaindustrie", "tr": "ilaç",
                       "ar": "الصناعات الدوائية"},
    "materiaux": {"fr": "matériaux de construction", "en": "building materials", "de": "Baustoffe",
                  "tr": "yapı malzemeleri", "ar": "مواد البناء"},
    "bois": {"fr": "bois et ameublement", "en": "wood and furniture", "de": "Holz und Möbel", "tr": "ahşap ve mobilya",
             "ar": "الخشب والأثاث"},
    "logistique": {"fr": "logistique et stockage", "en": "logistics and warehousing", "de": "Logistik und Lagerung",
                   "tr": "lojistik ve depolama", "ar": "اللوجستيك والتخزين"},
    "recyclage": {"fr": "recyclage et valorisation des déchets", "en": "recycling and waste recovery",
                  "de": "Recycling und Abfallverwertung", "tr": "geri dönüşüm", "ar": "رسكلة وتثمين النفايات"},
    "energie": {"fr": "énergies renouvelables", "en": "renewable energy", "de": "erneuerbare Energien",
                "tr": "yenilenebilir enerji", "ar": "الطاقات المتجددة"},
    "artisanat": {"fr": "artisanat et petits métiers", "en": "crafts and small trades", "de": "Handwerk",
                  "tr": "el sanatları", "ar": "الحرف والصناعات التقليدية"},
}

# Balises BCP 47 : tunisien = aeb, algérien = arq, libyen = ayl ; « -Latn » = arabizi.
TAG_VARIANTE = {"fr": "fr", "en": "en", "de": "de", "tr": "tr", "ar": "ar", "tn": "aeb", "dz": "arq", "ly": "ayl",
                "tn_az": "aeb-Latn", "dz_az": "arq-Latn", "ly_az": "ayl-Latn"}
_ARABIZI = re.compile(r"[a-z][235679][a-z]|^[235679][a-z]|[a-z][3579]$")
_TR = re.compile(r"[ışğç]|(?:si|lar|ler|ik|uk)$|^(?:ipotek|tapu|izin|yasak|mevcut|bos|musait|yakin|ucuz|merhaba|selam|sagol|liman|tesvik|hibe|belge|evrak|yatirim|sanayi|ucret|fiyat|"
                 r"otoyol|tren|depo|gida|tekstil|ilac|kimya|makine|plastik|elektronik|baslik|balik|cevre|yapi|imar|ihale)")
_DE = re.compile(r"[äöüß]|sch|ung$|keit$|gebiet|grundst|gelande|hypothek|loschung|eigentumer|kaufer|mochte|nahe|nachsten|"
                 r"erlaubt|verboten|zulassig|verfugbar|frei$|gunstig|vergleichen|danke|hallo|guten tag|suche|brauche|unterlagen|schritte|verfahren|kosten|preis|hafen|bahnhof|"
                 r"flughafen|autobahn|erdgas|strom|wasser|abwasser|lager|holz|fisch|gebuhr|frist|bauen|antrag|kaufen|"
                 r"kredit|darlehen|zuschuss|forderung|textil|chemie|projekt|fabrik|olivenol|umwelt|handwerk|kontakt|vertrag")
_EN = re.compile(r"^(?:plot|plots|land|harbou?r|seaport|airport|railway|train station|highway|motorway|natural gas|"
                 r"mortgage|release of mortgage|land status|land certificate|final contract|title deed|certified copy|"
                 r"auction|auctions|buy|purchase|acquire|application|apply for a plot|documents required|paperwork|papers|"
                 r"steps|process|how to|requirements|criteria|eligible|how long|how much time|deadline|time limit|price|"
                 r"cost|costs|how much|fee|fees|obligations of the buyer|forfeiture|build|construction deadline|"
                 r"change of activity|change activity|resell|building rules|building permit|height|utilities|"
                 r"electricity|water supply|sewage|incentives?|subsid(?:y|ies)|grant|tax exemption|regional development|"
                 r"contact us|phone|address|equity|own funds|available|vacant|register project|allowed|permitted|"
                 r"forbidden|prohibited|not allowed|bank|loan|project|factory|plant|invest|fishing|fish|seafood|food|"
                 r"olive oil|dates|dairy|canning|clothing|garment|mechanical|metal|plastic|electronics|chemical|"
                 r"pharmaceutical|cement|concrete|wood|furniture|logistics|warehouse|recycling|waste|solar|renewable|"
                 r"craft|handicraft|industrial zone|industrial park|owner|owners|who bought|names of investors|cheap|"
                 r"cheaper)$")


def etiquette(forme: str) -> str:
    """Balise de langue d'une forme du lexique (étiquetage automatique, à relire)."""
    if re.search(r"[؀-ۿ]", forme):
        return "ar"
    f = forme.lower()
    if _ARABIZI.search(f) or f in {"nechri", "nichri", "matlab", "betta", "mina", "marsa", "matar", "chrout", "kifech",
                                   "kifach", "kif", "imtiyazat", "mon7a", "nitassel", "nebni", "rkhis", "ard", "sardin"}:
        return "aeb-Latn"
    if _EN.search(f):
        return "en"
    if _DE.search(f):
        return "de"
    if _TR.search(f):
        return "tr"
    return "fr"


def uri(concept: str) -> URIRef:
    """« Secteur/peche » -> afi:Secteur_peche ; « Gouvernorat/20 » -> afi:Gouvernorat_20."""
    return AFI[re.sub(r"[^A-Za-z0-9_]", "_", concept.replace("/", "_"))]


# Concept du lexique -> famille de l'ontologie
def _famille(concept: str) -> URIRef | None:
    tete = concept.split("/")[0]
    if concept.startswith("Theme/"):
        sujet = concept.split("/")[1]
        if sujet in ("incitations", "developpement_regional", "fonds_propres"):
            return AFI.Incitation
        if sujet in ("contact", "prix", "disponibilite"):
            return AFI.Notion
        return AFI.Demarche
    return {"Service": AFI.ServiceAFI, "Secteur": AFI.SecteurActivite, "Commodite": AFI.Commodite,
            "Organisme": AFI.Organisme, "Banque": AFI.Organisme}.get(tete)


def construire() -> Graph:
    g = Graph()
    g.bind("afi", AFI)
    g.bind("owl", OWL)
    g.bind("skos", SKOS)
    onto = URIRef(str(AFI).rstrip("#"))
    g.add((onto, RDF.type, OWL.Ontology))
    g.add((onto, RDFS.label, Literal("Ontologie de l'Agence Foncière Industrielle (Dalila)", lang="fr")))
    g.add((onto, OWL.versionInfo, Literal(date.today().isoformat())))

    # --- Classes : 9 familles, sous-classes, disjonction ------------------------------------------------------------
    for cls, lib in FAMILLES.items():
        g.add((AFI[cls], RDF.type, OWL.Class))
        g.add((AFI[cls], RDFS.label, Literal(lib, lang="fr")))
    for sous, sur, lib in (("Gouvernorat", "Lieu", "Gouvernorat"), ("ZoneIndustrielle", "Lieu", "Zone industrielle"),
                           ("Notion", "Demarche", "Notion administrative"),
                           ("AccesCommodite", None, "Accès d'une zone à une commodité")):
        g.add((AFI[sous], RDF.type, OWL.Class))
        g.add((AFI[sous], RDFS.label, Literal(lib, lang="fr")))
        if sur:
            g.add((AFI[sous], RDFS.subClassOf, AFI[sur]))
    disj = BNode()
    g.add((disj, RDF.type, OWL.AllDisjointClasses))
    liste = BNode()
    Collection(g, liste, [AFI[c] for c in FAMILLES])
    g.add((disj, OWL.members, liste))
    g.add((AFI.Gouvernorat, OWL.disjointWith, AFI.ZoneIndustrielle))
    for forme in CONCEPTS["Lot"]:
        g.add((AFI.Lot, RDFS.label, Literal(forme, lang=etiquette(forme))))
    for forme in CONCEPTS["Zone"]:
        g.add((AFI.ZoneIndustrielle, RDFS.label, Literal(forme, lang=etiquette(forme))))
    for forme in CONCEPTS["Projet"]:
        g.add((AFI.Projet, RDFS.label, Literal(forme, lang=etiquette(forme))))

    # --- Propriétés ---------------------------------------------------------------------------------------------------
    objets = {
        "situeDans": (None, AFI.Lieu, "situé dans"), "aAcces": (AFI.ZoneIndustrielle, AFI.AccesCommodite, "a accès à"),
        "commodite": (AFI.AccesCommodite, AFI.Commodite, "commodité"),
        "beneficieDe": (AFI.ZoneIndustrielle, AFI.Incitation, "bénéficie de"),
        "relevDe": (AFI.SecteurActivite, AFI.Organisme, "relève de l'organisme"),
        "exclusDe": (AFI.SecteurActivite, AFI.Incitation, "exclu de l'incitation"),
        "necessiteProximite": (AFI.SecteurActivite, AFI.Commodite, "nécessite la proximité de"),
        "offertPar": (AFI.ServiceAFI, AFI.Organisme, "offert par"),
        "aSecteur": (AFI.Projet, AFI.SecteurActivite, "a pour secteur"),
        "concerne": (AFI.Demarche, AFI.ServiceAFI, "concerne"),
    }
    for p, (dom, rng, lib) in objets.items():
        g.add((AFI[p], RDF.type, OWL.ObjectProperty))
        g.add((AFI[p], RDFS.label, Literal(lib, lang="fr")))
        if dom is not None:
            g.add((AFI[p], RDFS.domain, dom))
        g.add((AFI[p], RDFS.range, rng))
    donnees = {"idBase": XSD.string, "distanceKm": XSD.decimal, "fraisDT": XSD.decimal, "connaissanceId": XSD.integer,
               "primeInvestissementPct": XSD.decimal, "primePlafondMDT": XSD.decimal, "infrastructurePct": XSD.decimal,
               "exonerationISAns": XSD.integer, "exonerationCNSSAns": XSD.integer, "groupe": XSD.integer,
               "secteurPrioritaire": XSD.boolean, "developpementRegional": XSD.boolean, "source": XSD.anyURI,
               "cahierDesCharges": XSD.anyURI, "nombreEmplois": XSD.integer, "montantInvestissementDT": XSD.decimal}
    for p, typ in donnees.items():
        g.add((AFI[p], RDF.type, OWL.DatatypeProperty))
        g.add((AFI[p], RDFS.range, typ))
    g.add((AFI.situeDans, RDF.type, OWL.TransitiveProperty))  # lot -> zone -> gouvernorat

    # --- Concepts du lexique (synonymes multilingues) -------------------------------------------------------------------
    for concept, formes in CONCEPTS.items():
        fam = _famille(concept)
        if fam is None:
            continue
        s = uri(concept)
        g.add((s, RDF.type, OWL.NamedIndividual))
        g.add((s, RDF.type, fam))
        for forme in dict.fromkeys(formes):
            g.add((s, RDFS.label, Literal(forme, lang=etiquette(forme))))

    # --- Services de l'AFI ------------------------------------------------------------------------------------------------
    afi_org = uri("Organisme/AFI")
    g.add((afi_org, RDF.type, AFI.Organisme))
    g.add((afi_org, RDFS.label, Literal("Agence Foncière Industrielle", lang="fr")))
    g.add((afi_org, RDFS.label, Literal("الوكالة العقارية الصناعية", lang="ar")))
    for service, info in regles.SERVICES.items():
        s = uri(f"Service/{service}")
        g.add((s, RDF.type, AFI.ServiceAFI))
        g.add((s, AFI.offertPar, afi_org))
        for var, nom in SERVICES_NOMS[service].items():
            g.add((s, RDFS.label, Literal(nom, lang=TAG_VARIANTE[var])))
        if info["frais_dt"]:
            g.add((s, AFI.fraisDT, Literal(info["frais_dt"], datatype=XSD.decimal)))
        ids = info["connaissances"]
        for cid in (ids if isinstance(ids, list) else [i for v in ids.values() for i in v]):
            g.add((s, AFI.connaissanceId, Literal(cid, datatype=XSD.integer)))
        g.add((s, AFI.source, Literal(regles.SOURCES["afi_services"][1], datatype=XSD.anyURI)))
    g.add((uri("Theme/documents"), AFI.concerne, uri("Service/acquisition")))

    # --- Organismes et incitations (règles sourcées) ------------------------------------------------------------------
    for sigle, (nom, url) in regles.ORGANISMES.items():
        s = uri(f"Organisme/{sigle}")
        g.add((s, RDF.type, AFI.Organisme))
        g.add((s, RDFS.label, Literal(nom, lang="fr")))
        if url:
            g.add((s, AFI.source, Literal(url, datatype=XSD.anyURI)))
    src_tia = Literal(regles.SOURCES["tia_incitations"][1], datatype=XSD.anyURI)
    for groupe, inc in regles.INCITATIONS_DR.items():
        s = AFI[f"Incitation_DR_groupe{groupe}"]
        g.add((s, RDF.type, AFI.Incitation))
        g.add((s, RDFS.label, Literal(f"Incitations du développement régional — groupe {groupe}", lang="fr")))
        g.add((s, AFI.groupe, Literal(groupe, datatype=XSD.integer)))
        g.add((s, AFI.primeInvestissementPct, Literal(inc["prime_investissement_pct"], datatype=XSD.decimal)))
        g.add((s, AFI.primePlafondMDT, Literal(inc["prime_plafond_mdt"], datatype=XSD.decimal)))
        g.add((s, AFI.infrastructurePct, Literal(inc["infrastructure_pct"], datatype=XSD.decimal)))
        g.add((s, AFI.exonerationISAns, Literal(inc["exoneration_is_ans"], datatype=XSD.integer)))
        g.add((s, AFI.exonerationCNSSAns, Literal(inc["exoneration_cnss_ans"], datatype=XSD.integer)))
        g.add((s, AFI.source, src_tia))
    for groupe in regles.INCITATIONS_DR:
        g.add((AFI[f"Incitation_DR_groupe{groupe}"], RDFS.seeAlso, uri("Theme/developpement_regional")))
    for secteur in [k for k in CONCEPTS if k.startswith("Secteur/")]:
        s = uri(secteur)
        for lang, nom in NOMS_SECTEURS.get(secteur.split("/")[1], {}).items():
            g.add((s, SKOS.prefLabel, Literal(nom, lang=lang)))
        g.add((s, AFI.relevDe, uri(f"Organisme/{regles.organisme_competent(secteur)}")))
        if secteur in regles.SECTEURS_PRIORITAIRES:
            g.add((s, AFI.secteurPrioritaire, Literal(True)))
        if secteur in regles.EXCLUES_DR:
            for groupe in regles.INCITATIONS_DR:
                g.add((s, AFI.exclusDe, AFI[f"Incitation_DR_groupe{groupe}"]))
    # Proximité utile au secteur (exemple du cahier des charges, BF20 : pêche -> zones proches d'un port).
    for secteur, commodite in regles.PROXIMITE_SECTEUR.items():
        g.add((uri(secteur), AFI.necessiteProximite, uri(f"Commodite/{commodite}")))

    # --- Lieux, zones, lots, accès (base de l'AFI) ---------------------------------------------------------------------
    for gid, (fr, ar) in GOUVERNORATS.items():
        s = uri(f"Gouvernorat/{gid}")
        g.add((s, RDF.type, AFI.Gouvernorat))
        g.add((s, AFI.idBase, Literal(str(gid))))
        g.add((s, RDFS.label, Literal(fr, lang="fr")))
        g.add((s, RDFS.label, Literal(ar, lang="ar")))
        for forme in GOUV_FORMES.get(gid, []):
            g.add((s, RDFS.label, Literal(forme, lang=etiquette(forme))))
    ref = referentiel()
    avec_cahier = zones_avec_cahier()
    from app.config import get_settings
    base = get_settings().documents_base_url
    for z in ref.zones.values():
        s = AFI[f"Zone_{z.id}"]
        g.add((s, RDF.type, AFI.ZoneIndustrielle))
        g.add((s, AFI.idBase, Literal(str(z.id))))
        g.add((s, RDFS.label, Literal(z.nom, lang="fr")))
        if z.nom_ar:
            g.add((s, RDFS.label, Literal(z.nom_ar, lang="ar")))
        g.add((s, AFI.situeDans, uri(f"Gouvernorat/{z.gouv_id}")))
        g.add((s, AFI.developpementRegional, Literal(z.dev_regional)))
        if z.dev_regional and z.groupe:
            g.add((s, AFI.beneficieDe, AFI[f"Incitation_DR_groupe{z.groupe}"]))
        for type_doc, chemin, _ in z.documents:
            if type_doc == "cahier_charges":
                g.add((s, AFI.cahierDesCharges, Literal(base + chemin, datatype=XSD.anyURI)))
        if z.id in avec_cahier:
            g.add((s, RDFS.comment, Literal("Cahier des charges indexé par article (OCR)", lang="fr")))
        for fam, (libelle, km) in z.commodites.items():
            if km is None or fam not in ("port", "aeroport", "gare", "autoroute"):
                continue
            acces = AFI[f"Acces_{z.id}_{fam}"]
            g.add((acces, RDF.type, AFI.AccesCommodite))
            g.add((acces, AFI.commodite, uri(f"Commodite/{fam}")))
            g.add((acces, AFI.distanceKm, Literal(km, datatype=XSD.decimal)))
            if libelle:
                g.add((acces, RDFS.label, Literal(libelle, lang="fr")))
            g.add((s, AFI.aAcces, acces))
        for lot in z.lots_disponibles:
            l = AFI[f"Lot_{lot.id}"]
            g.add((l, RDF.type, AFI.Lot))
            g.add((l, AFI.idBase, Literal(str(lot.id))))
            g.add((l, AFI.situeDans, s))
    return g


@lru_cache
def _graphe_base() -> Graph:
    """Graphe de référence (export Turtle s'il existe, sinon construit)."""
    if FICHIER_TTL.exists():
        g = Graph()
        g.parse(FICHIER_TTL, format="turtle")
        g.bind("afi", AFI)
        return g
    return construire()


def triplets_appris() -> list[tuple]:
    """Synonymes appris et publiés -> rdfs:label balisés (BF18), avec leur provenance (rdfs:comment)."""
    from app.apprentissage.registre import _actifs
    out = []
    for a in _actifs():
        if a["type"] == "synonyme":
            out.append((uri(a["cible"]), RDFS.label, Literal(a["cle"], lang=TAG_VARIANTE.get(a.get("lang") or "", "und"))))
    return out


@lru_cache
def graphe() -> Graph:
    """Graphe en mémoire : graphe de référence + ajouts appris actifs (retirés dès qu'ils sont annulés)."""
    g = Graph()
    g.bind("afi", AFI)
    for t in _graphe_base():
        g.add(t)
    for t in triplets_appris():
        g.add(t)
    return g


def exporter(g: Graph, fichier: Path = FICHIER_TTL) -> Path:
    fichier.parent.mkdir(parents=True, exist_ok=True)
    g.serialize(fichier, format="turtle")
    return fichier
