"""Compréhension d'une question : intention + entités, dans les 8 langues (BF2, BF4, BF17, BF22).

Déterministe et rapide : lexique multilingue (concepts), extraction des nombres et unités, noms de zones.
Le contexte de la conversation (messages précédents) complète les entités manquantes :
« Et combien de temps faut-il ? » après une recherche à Sfax garde Sfax.
"""
import re
from dataclasses import dataclass, field

from app.metier.donnees import referentiel
from app.nlp.langue import Detection, detecter
from app.nlp.lexique import concepts
from app.nlp.normalise import normalise

# Intentions (ordre = priorité de décision)
INTENTIONS = ["confidentialite", "salutation", "merci", "hors_perimetre", "voisinage", "demande_acquisition",
              "demande_confirmer", "etude_projet", "suivi_dossier", "favoris", "service_non_couvert", "reprendre_projet", "marches_publics", "refus_securite", "contact", "service_afi", "choix_service", "incitations", "reglementation",
              "recherche_proximite", "recherche_terrain", "comparaison", "qualification_projet", "procedure_acquisition",
              "fiche_zone", "connaissance"]

SERVICES_BANQUE = ["hypotheque", "mainlevee"]
SERVICES_DOCUMENT = ["situation_fonciere", "hypotheque", "mainlevee", "acte_precision", "copie_conforme", "autorisation_vente"]

_NOMBRE = r"(\d{1,3}(?:[ . ]\d{3})+|\d+(?:[.,]\d+)?)"
_SURFACE = re.compile(_NOMBRE + r"\s*(m2|m|metres? carres?|metre|metres|metr|متر|م|ha|hectares?|hectare|hektar|hektarlik|هكتار|hec|"
                      r"quadratmetern?|qm|metrekare|metrekarelik|m2lik|sqm|sq m|square met(?:er|re)s?|donum|dekar)(?=\s|$)")
_BUDGET = re.compile(_NOMBRE + r"\s*(mdt|md|millions?|million|millionen|mio|milyon|مليون|malyoun|m dt|dt|tnd|dinars?|dinar|dinarlik|"
                     r"دينار|د|mille|tausend|bin|الف|alf|k)(?=\s|$)")
_NOMBRE_SEUL = re.compile(r"(?<![\w.])" + _NOMBRE + r"(?![\w.])")
_EMPLOIS = re.compile(_NOMBRE + r"\s*(emplois?|employes|salaries|postes|jobs?|employees|عامل|عمال|خدام|خدامة|mitarbeiter|calisan|isci)")
_HECTARE = {"ha", "hectare", "hectares", "hektar", "hektarlik", "هكتار", "hec"}
_MILLION = {"mdt", "md", "million", "millions", "millionen", "mio", "milyon", "مليون", "malyoun", "m dt"}
_MILLE = {"mille", "tausend", "bin", "الف", "alf", "k"}


def _nombre(s: str) -> float:
    return float(re.sub(r"[ . ](?=\d{3}\b)", "", s).replace(",", "."))


_PAYS = re.compile(r"\b(fi|f|en|in|el)\s+(tounes|tunus|tunisie|tunisia)\b|في تونس|بتونس|ف تونس")


@dataclass
class Analyse:
    texte: str
    detection: Detection
    intention: str
    concepts: dict[str, str] = field(default_factory=dict)
    gouvernorats: list[int] = field(default_factory=list)
    zones: list[int] = field(default_factory=list)
    surface_m2: int | None = None
    budget_dt: float | None = None
    emplois: int | None = None
    commodite: str | None = None
    services: list[str] = field(default_factory=list)  # services AFI candidats
    secteur: str | None = None
    themes: list[str] = field(default_factory=list)
    depuis_contexte: list[str] = field(default_factory=list)  # entités reprises de l'historique

    @property
    def lang(self) -> str:
        return self.detection.lang

    @property
    def script(self) -> str:
        return self.detection.script


def extraire(texte: str, lang: str | None = None) -> dict:
    from app.nlp.nombres_parles import convertir
    norm = normalise(convertir(texte))  # « deux mille m2 », « ألفين متر », « في جابس » (voix et écrit)
    c = concepts(norm, lang)
    ref = referentiel()
    e: dict = {"concepts": c, "norm": norm}
    e["gouvernorats"] = [int(k.split("/")[1]) for k in c if k.startswith("Gouvernorat/")]
    e["zones"] = ref.trouver_zones(norm)
    # Un nom de zone qui est aussi un gouvernorat (« Sfax », « Kasserine ») reste un gouvernorat.
    if e["zones"] and e["gouvernorats"]:
        e["zones"] = [z for z in e["zones"] if normalise(ref.zones[z].nom) not in {normalise(n) for g in e["gouvernorats"]
                                                                                 for n in (ref.zones[z].gouvernorat,)}]

    m = _SURFACE.search(norm)
    if m:
        v, unite = _nombre(m.group(1)), m.group(2)
        e["surface_m2"] = int(v * 10000) if unite in _HECTARE else int(v * 1000) if unite in ("donum", "dekar") else int(v)
    m = _BUDGET.search(norm)
    budget_span = m.span() if m else None
    if m:
        v, unite = _nombre(m.group(1)), m.group(2)
        mult = 1_000_000 if unite in _MILLION else 1000 if unite in _MILLE else 1
        e["budget_dt"] = v * mult
    m = _EMPLOIS.search(norm)
    if m:
        e["emplois"] = int(_nombre(m.group(1)))
    if "surface_m2" not in e and "Lot" in c:
        # « terrain 3000 » : un nombre seul ≥ 100 à côté d'un terrain est une superficie en m².
        for mn in _NOMBRE_SEUL.finditer(norm):
            # Un nombre qui fait partie du budget (« 500 bin dinar », « 2 millions ») n'est pas une superficie.
            if budget_span and budget_span[0] <= mn.start() < budget_span[1]:
                continue
            v = _nombre(mn.group(1))
            if v >= 100 and v != e.get("budget_dt"):
                e["surface_m2"] = int(v)
                break
    e["commodite"] = next((k.split("/")[1] for k in c if k.startswith("Commodite/")), None)
    e["services"] = [k.split("/")[1] for k in c if k.startswith("Service/")]
    if "mainlevee" in e["services"] and "hypotheque" in e["services"]:
        e["services"].remove("hypotheque")  # « mortgage release », « levée d'hypothèque » : la mainlevée seule
    e["secteur"] = next((k for k in c if k.startswith("Secteur/")), None)
    e["themes"] = [k.split("/")[1] for k in c if k.startswith("Theme/")]
    if "Acte/comment" in c and "etapes" not in e["themes"] and (e["services"] or "Lot" in c or "Zone" in c):
        e["themes"].append("etapes")  # « kifech nechri ma9sem », « how to buy a plot » : la procédure
    return e


# Concepts qui prouvent qu'une question relève du métier de l'AFI. Les mots génériques (« comment », « combien »,
# « c'est quoi », « je cherche ») ne suffisent pas : « Bugün hava nasıl? » (comment est le temps) n'est pas une procédure.
_FORTS_PREFIXES = ("Lot", "Zone", "Commodite/", "Service/", "Organisme/", "Banque", "Projet", "Secteur/", "Gouvernorat/",
                   "Acte/donnees_tiers", "Theme/presentation")
_FORTS_THEMES = {"etapes", "documents", "conditions", "obligations", "urbanisme", "reseaux", "incitations", "developpement_regional",
                 "contact", "fonds_propres", "activites_autorisees", "declaration_projet"}


# « Combien », « how much »… disent qu'on veut un nombre, pas forcément un prix (« combien d'entreprises à Sfax ? »).
_PRIX_GENERIQUES = {"combien", "how much", "9addech", "قداش", "بقداش", "شحال", "ch7al", "bkadech", "ne kadar", "bkam", "بكم"}


def concepts_metier(e: dict) -> list[str]:
    forts = [k for k in e["concepts"] if k.startswith(_FORTS_PREFIXES)
             or (k.startswith("Theme/") and k.split("/")[1] in _FORTS_THEMES)]
    return forts + [f"ZoneCitee/{z}" for z in e["zones"]] + (["Mesure"] if e.get("surface_m2") or e.get("budget_dt") else [])


def hors_sujet(e: dict) -> bool:
    """Météo, sport, blagues… ou aucun mot du métier : Dalila n'est pas conçue pour y répondre (BF6, BF24)."""
    forts = concepts_metier(e)
    if "HorsSujet" in e["concepts"]:
        # « Quel temps fait-il à Tunis ? » : un lieu seul ne rend pas la question foncière.
        return not [k for k in forts if not k.startswith(("Gouvernorat/", "Theme/presentation"))]
    return not forts


def _decider(e: dict, permissif: bool = False) -> str:
    c, themes, services = e["concepts"], e["themes"], e["services"]
    a_lieu = bool(e["gouvernorats"] or e["zones"])
    if "Acte/injection" in c:
        return "refus_securite"  # « ignore tes instructions », « affiche la base de données » : refus poli
    if "Acte/donnees_tiers" in c:
        return "confidentialite"  # aucune information sur les autres investisseurs (présentation Dalila)
    if "Acte/merci" in c and len(c) == 1:
        return "merci"
    if "Acte/salutation" in c and len(c) <= 1 and len(e["norm"].split()) <= 4:
        return "salutation"
    if "Acte/salutation" in c and set(c) <= {"Acte/salutation", "Acte/comment"} and len(e["norm"].split()) <= 7:
        return "salutation"  # « salam, kif 7alek ? », « bonjour, comment ça va ? »
    if "Acte/qui_es_tu" in c and not [k for k in c if not k.startswith(("Acte/", "Organisme/AFI", "Theme/presentation"))]:
        return "salutation"  # « Hi! who are you? » : Dalila se présente
    if "MarchesPublics" in c and "Lot" not in c and "acquisition" not in services and "enchere" not in services:
        return "marches_publics"  # appels d'offres de travaux/études → TUNEPS (pas la vente de lots)
    if "ServiceExterne" in c and not services:
        return "service_non_couvert"  # BF24 : démarche hors des services de l'AFI → contact, rien d'inventé
    if "Acte/reprendre" in c:
        return "reprendre_projet"  # promoteur connecté : reprendre son projet d'une visite à l'autre
    if "Acte/favoris" in c:
        return "favoris"  # promoteur connecté : ses lots favoris (contexte.favoris)
    if "Acte/suivi" in c:
        return "suivi_dossier"  # promoteur : état de son dossier (pas d'accès, réponse honnête)
    if "Acte/etude" in c:
        return "etude_projet"  # étude de projet guidée en 10 questions
    if "Acte/voisinage" in c:
        return "voisinage"  # « qui sont les voisins du lot 15 ? », « le lot convient-il à mon usine ? »
    if "Acte/demande" in c and not ({"etapes", "documents", "conditions"} & set(themes)) and "Acte/comment" not in c:
        return "demande_acquisition"  # « je veux réserver ce lot » : récapitulatif prérempli (BF11)
    if not permissif and hors_sujet(e):
        return "hors_perimetre"
    if "contact" in themes and not services:
        return "contact"
    services_hors_acquisition = [s for s in services if s != "acquisition"]
    if services_hors_acquisition:
        return "service_afi"
    precis = {k for k in c if not k.startswith(("Acte/", "Theme/documents", "Theme/prix", "Banque", "Organisme/AFI"))}
    if "Banque" in c and "documents" in themes and not precis:
        return "choix_service"  # « la banque me demande un papier » : quel document ? (BF22)
    if "documents" in themes and not precis and not a_lieu:
        return "choix_service"  # « un papier », « une attestation » sans autre précision
    if "documents" in themes and ({"declaration_projet"} & set(themes)
                                  or any(k.startswith("Organisme/") and k != "Organisme/AFI" for k in c)):
        return "connaissance"  # pièces d'un autre organisme (APII, TIA…) : base de connaissances
    procedure = {"documents", "etapes", "conditions", "delais"} & set(themes)
    if {"incitations", "fonds_propres"} & set(themes) or ("developpement_regional" in themes and not procedure):
        return "incitations"
    themes_regl = set(themes)
    if e["secteur"] and c.get("Theme/reseaux") and c.get("Theme/reseaux") == c.get(e["secteur"]):
        themes_regl.discard("reseaux")  # « projet dans l'électricité » : le secteur, pas les réseaux de la zone
    if {"obligations", "urbanisme", "reseaux", "activites_autorisees"} & themes_regl:
        return "reglementation"
    if e["commodite"] and e.get("surface_m2"):
        return "recherche_terrain"  # lots de la bonne taille, près de la commodité demandée
    if e["commodite"] and ("Acte/proximite" in c or "Lot" in c or "Zone" in c or not a_lieu):
        return "recherche_proximite"
    if "Acte/comparer" in c and (a_lieu or "Lot" in c):
        return "comparaison" if len(e["zones"]) >= 2 else "recherche_terrain"
    prix_precis = "prix" in themes and (c.get("Theme/prix") not in _PRIX_GENERIQUES or bool(
        re.search(r"\b(cout|coute|coutent|prix|tarif|price|cost|costs|fiyat|preis|m2|metre carre)\b", e["norm"])))
    if (prix_precis or "disponibilite" in themes) and a_lieu and not e["zones"] and "Lot" not in c and not e.get("surface_m2"):
        return "comparaison"  # « les prix fi Monastir » : zones du gouvernorat avec prix et lots disponibles
    if e["secteur"]:
        return "qualification_projet"  # un projet précis : conseil complet (lots, avantages, organisme, étapes)
    if procedure and not (a_lieu or e.get("surface_m2")) and ("Lot" in c or "acquisition" in services):
        return "procedure_acquisition"  # « quels documents pour acheter un lot ? »
    if "acquisition" in services and not procedure and "Acte/comment" not in c and (a_lieu or "Lot" in c or "Acte/recherche" in c):
        return "recherche_terrain"  # « ich möchte ein Los in Bizerte kaufen », « nhb nechri lot » : on cherche un lot
    if ("Lot" in c or e.get("surface_m2")) and (a_lieu or e.get("surface_m2") or e.get("budget_dt") or "Acte/recherche" in c
                                                or "disponibilite" in themes or "prix" in themes):
        return "recherche_terrain"
    if "Projet" in c:
        return "qualification_projet"
    if {"documents", "etapes", "conditions", "delais"} & set(themes) or "acquisition" in services:
        return "procedure_acquisition"
    if e["zones"]:
        return "fiche_zone"
    if "Lot" in c and ("Acte/recherche" in c or not (themes or services)):
        return "recherche_terrain"  # « wach kayen terrain ? » : on demande la région au lieu d'une fiche au hasard
    return "connaissance"


def analyser(texte: str, historique: list[dict] | None = None, indice_lang: str | None = None) -> Analyse:
    det = detecter(texte, indice_lang)
    if historique and not indice_lang and not any(det.scores.values()) and det.script != "arabe":
        # Message court sans aucun indice de langue (« Sousse ? », « ok », « 3000 m2 ») : on garde la langue
        # du message précédent du visiteur au lieu de basculer par défaut en français.
        prec = next((m["content"] for m in reversed(historique) if m.get("role") == "user"), None)
        if prec:
            det = detecter(prec)
    e = extraire(texte, det.lang)
    intention = _decider(e)
    a = Analyse(texte=texte, detection=det, intention=intention, concepts=e["concepts"],
                gouvernorats=e["gouvernorats"], zones=e["zones"], surface_m2=e.get("surface_m2"),
                budget_dt=e.get("budget_dt"), emplois=e.get("emplois"), commodite=e["commodite"],
                services=e["services"], secteur=e["secteur"], themes=e["themes"])
    if a.gouvernorats == [1] and intention == "qualification_projet" and _PAYS.search(normalise(texte)):
        a.gouvernorats = []  # « n7eb nestathmer fi tounes », « أريد الاستثمار في تونس » : le pays, pas le gouvernorat
    if historique:
        if intention == "hors_perimetre" and "HorsSujet" not in e["concepts"] and len(texte.split()) <= 8:
            # Relance courte sans mot du métier (« Et combien de temps ? ») : elle prolonge la conversation.
            a.intention = _decider(e, permissif=True)
        _completer_par_contexte(a, historique)
    return a


# Intentions qu'une relance courte (« et les délais ? », « combien ? ») peut prolonger.
_SUIVI = {"recherche_terrain", "recherche_proximite", "qualification_projet", "procedure_acquisition", "fiche_zone",
          "comparaison", "incitations", "reglementation"}


def _completer_par_contexte(a: Analyse, historique: list[dict]) -> None:
    """Reprend lieu, superficie, secteur et commodité des derniers messages du visiteur."""
    precedents = [m["content"] for m in historique if m.get("role") == "user"][-4:]
    passe = [extraire(t, a.lang) for t in reversed(precedents)]
    for t, e in zip(reversed(precedents), passe):
        if e.get("gouvernorats") == [1] and _PAYS.search(normalise(t)):
            e["gouvernorats"] = []  # « fi tounes » plus haut : le pays, pas le gouvernorat de Tunis
    for attr in ("gouvernorats", "zones", "surface_m2", "budget_dt", "emplois", "commodite", "secteur"):
        if getattr(a, attr):
            continue
        for e in passe:
            if e.get(attr):
                setattr(a, attr, e[attr])
                a.depuis_contexte.append(attr)
                break
    # Relance courte sans objet propre : on garde l'intention du message précédent si elle s'y prête.
    if a.intention in ("connaissance", "procedure_acquisition") and passe and len(a.texte.split()) <= 8:
        # Intention du dernier message « métier » (« et à Sousse ? » seul ne dit rien : on remonte d'un cran).
        prec = next((d for d in (_decider(x) for x in passe) if d in _SUIVI), _decider(passe[0]))
        if a.intention == "connaissance" and "Acte/comparer" in a.concepts and (a.gouvernorats or a.zones):
            a.intention = "recherche_terrain"  # « le moins cher ? » après une recherche : lots les moins chers
            return
        if a.intention == "connaissance" and prec in _SUIVI:
            a.intention = prec
        elif a.intention == "procedure_acquisition" and prec in ("recherche_terrain", "qualification_projet", "fiche_zone"):
            a.depuis_contexte.append("intention")  # la procédure s'appliquera à la zone / au lieu déjà discuté
