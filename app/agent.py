"""Décision et rédaction : une fonction par intention (agent à outils, BF4, BF6, BF10, BF22, BF23).

Chaque réponse suit la règle de la présentation Dalila : des lots réels, le prix et la disponibilité issus des
données, les avantages applicables, la prochaine étape proposée, et la source de l'information.
"""
import re
from dataclasses import dataclass, field

from app import llm
from app.config import get_settings
from app.metier.donnees import Zone, referentiel
from app.metier.recherche_texte import zones_avec_cahier
from app.metier import outils, regles
from app.nlp.comprehension import SERVICES_BANQUE, SERVICES_DOCUMENT, Analyse
from app.nlp.lexique import EXPANSION_FR, FORME_FR
from app.nlp.normalise import normalise
from app.redaction.textes import M, SECTEURS_NOMS, SERVICES_NOMS, nom_secteur, nom_service, nombre, t
from app.referentiel import GOUVERNORATS


@dataclass
class Reponse:
    message: str
    source: str
    action: str | None = None
    faits: list[str] = field(default_factory=list)  # textes sources (contrôle des chiffres)
    ref: str | None = None  # document qui a servi à répondre (K19, S5, U12, C…, A3) : journal et apprentissage


# ---------------------------------------------------------------------------- utilitaires de rédaction
def _zone_tag(z: Zone) -> str:
    return f"[[ZONE:{z.id}:{z.nom}]]"


def _gouv(z: Zone, v: str) -> str:
    fr, ar = GOUVERNORATS.get(z.gouv_id, ("?", "?"))
    return ar if v in ("ar", "tn", "dz", "ly") else fr


def _prix(z: Zone, v: str) -> str:
    return f"{nombre(z.prix_m2, v)} DT/m²" if z.prix_m2 else t("prix_sur_demande", v)


def _choix(*libelles: str) -> str:
    return "\n".join(f"[[CHOIX:{l}]]" for l in libelles)


def _officiel(texte_fr: str, v: str) -> tuple[str, bool]:
    """Texte officiel dans la langue du visiteur si une traduction fiable existe, sinon en français."""
    if v == "fr":
        return texte_fr, True
    traduit = llm.traduire(texte_fr, v)
    if not traduit and v in ("tn", "dz", "ly", "tn_az", "dz_az", "ly_az"):
        # Pas de version dans le dialecte : l'arabe standard est compris partout, mieux que le français.
        traduit = llm.traduire(texte_fr, "ar")
    if traduit:
        return f"{t('traduction_note', v)}\n{traduit}", True
    return f"{t('traduction_indisponible', v)}\n{texte_fr}", False


def _sans_source(texte: str) -> tuple[str, str | None]:
    """Sépare « (Source : …) » final du corps d'une connaissance."""
    i = texte.rfind("(Source")
    return (texte[:i].strip(), texte[i:].strip(" ()").replace("Source :", "").strip()) if i > 0 else (texte.strip(), None)


def _lieu_texte(a: Analyse, v: str) -> str:
    ref = referentiel()
    if a.zones:
        return ", ".join(ref.zones[z].nom for z in a.zones if z in ref.zones)
    if a.gouvernorats:
        return ", ".join(GOUVERNORATS[g][1 if v in ("ar", "tn", "dz", "ly") else 0] for g in a.gouvernorats)
    return t("toute_tunisie", v)


def _contact(v: str) -> str:
    return f"{t('relais_humain', v)}\n{get_settings().afi_contact}"


def _choix_surfaces(v: str) -> str:
    return _choix(*(t("environ_m2", v, surface=nombre(s, v)) for s in (1000, 3000, 5000, 10000)), t("peu_importe", v))


def _choix_gouvernorats(v: str) -> str:
    ref = referentiel()
    compte: dict[int, int] = {}
    for z in ref.zones.values():
        compte[z.gouv_id] = compte.get(z.gouv_id, 0) + len(z.lots_disponibles)
    top = sorted(compte, key=lambda g: -compte[g])[:5]
    return _choix(*(GOUVERNORATS[g][1 if v in ("ar", "tn", "dz", "ly") else 0] for g in top), t("peu_importe", v))


# ---------------------------------------------------------------------------- intentions
def salutation(a: Analyse, v: str) -> Reponse:
    return Reponse(t("salutation", v), "base")


def merci(a: Analyse, v: str) -> Reponse:
    return Reponse(t("merci", v), "base")


def confidentialite(a: Analyse, v: str) -> Reponse:
    return Reponse(f"{t('confidentialite', v)}\n\n{_contact(v)}", "base")


def contact(a: Analyse, v: str) -> Reponse:
    return Reponse(f"{t('contact_intro', v)}\n{get_settings().afi_contact}", "connaissance",
                   faits=[get_settings().afi_contact])


def recherche_terrain(a: Analyse, v: str, moins_cher: bool = False, forcer: bool = False) -> Reponse:
    moins_cher = moins_cher or "Acte/comparer" in a.concepts
    if not (a.gouvernorats or a.zones or a.surface_m2 or forcer):
        return Reponse(f"{t('question_lieu', v)}\n{_choix_gouvernorats(v)}", "base")
    lieu_demande = bool(a.gouvernorats or a.zones)
    if lieu_demande and not outils.zones_ciblees(a.gouvernorats, a.zones):
        # Gouvernorat sans zone de l'AFI (ex. Gafsa) : on le dit, puis on propose ailleurs au lieu d'un silence.
        entete = t("aucune_zone_lieu", v, lieu=_lieu_texte(a, v))
        autres, _ = outils.rechercher_lots([], [], a.surface_m2, a.budget_dt, a.commodite, moins_cher, limite=4)
        if not autres:
            return Reponse(f"{entete}\n\n{_contact(v)}", "lots")
        lignes = [entete, "", t("lots_entete", v, critere=t("toute_tunisie", v))] + [_ligne_lot(r, a, v) for r in autres]
        return _fin_recherche(lignes, autres, a, v)
    res, exacte = outils.rechercher_lots(a.gouvernorats, a.zones, a.surface_m2, a.budget_dt, a.commodite, moins_cher)
    critere = ", ".join(x for x in (t("environ_m2", v, surface=nombre(a.surface_m2, v)) if a.surface_m2 else "",
                                    _lieu_texte(a, v)) if x)
    if not res:
        if lieu_demande:
            # Aucun lot ici (ex. Ben Arous) : on le dit, puis on propose ce qui existe ailleurs.
            autres, _ = outils.rechercher_lots([], [], a.surface_m2, a.budget_dt, a.commodite, moins_cher, limite=4)
            if autres:
                lignes = [f"{_lieu_texte(a, v)} — {t('aucun_lot', v)}", "",
                          t("lots_entete", v, critere=t("toute_tunisie", v))] + [_ligne_lot(r, a, v) for r in autres]
                return _fin_recherche(lignes, autres, a, v)
        return Reponse(f"{t('aucun_lot', v)}\n\n{_contact(v)}", "lots")
    lignes = [t("lots_entete", v, critere=critere)]
    ailleurs: list = []
    if a.surface_m2 and not exacte:
        loin = lieu_demande and res[0].ecart > 0.5
        if loin:
            # Rien n'approche la superficie demandée dans ce lieu : on le dit clairement et on cherche ailleurs.
            plus_grand = max(l.surface for z in outils.zones_ciblees(a.gouvernorats, a.zones) for l in z.lots_disponibles)
            lignes.insert(0, t("plus_grand_lot", v, lieu=_lieu_texte(a, v), max=nombre(plus_grand, v),
                               surface=nombre(a.surface_m2, v)))
            ici = {r.zone.id for r in res}
            autres, _ = outils.rechercher_lots([], [], a.surface_m2, a.budget_dt, a.commodite, moins_cher, limite=8)
            ailleurs = [r for r in autres if r.zone.id not in ici and r.ecart <= 0.5][:3]
            res = res[:2]
        else:
            lignes.insert(0, t("plus_proches_surface", v))
    lignes += [_ligne_lot(r, a, v) for r in res]
    if ailleurs:
        lignes += ["", t("ailleurs_surface", v, surface=nombre(a.surface_m2, v))] + [_ligne_lot(r, a, v) for r in ailleurs]
    return _fin_recherche(lignes, res + ailleurs, a, v)


def _ligne_lot(r, a: Analyse, v: str) -> str:
    km = r.zone.commodites.get(a.commodite, ("", None))[1] if a.commodite else None
    extra = f" — {t('c_' + a.commodite, v)} {t('a_km', v, km=nombre(km, v))}" if km is not None else ""
    return (f"- [[LOT:{r.lot.id}:Lot {r.lot.numero}]] — {nombre(r.lot.surface, v)} m² — {_zone_tag(r.zone)} "
            f"({_gouv(r.zone, v)}) — {_prix(r.zone, v)}{extra}")


_COMPRIS = {
    "fr": ("J'ai compris : vous cherchez un terrain industriel{lieu}. Pour vous proposer le lot le plus adapté, précisez {manque}.",
           "la superficie souhaitée", "l'activité du projet", " et "),
    "en": ("Understood: you are looking for industrial land{lieu}. To suggest the best plot, please specify {manque}.",
           "the plot size", "the activity", " and "),
    "de": ("Verstanden: Sie suchen ein Industriegrundstück{lieu}. Für den passenden Vorschlag nennen Sie bitte {manque}.",
           "die gewünschte Fläche", "die Tätigkeit", " und "),
    "tr": ("Anladım: sanayi arsası arıyorsunuz{lieu}. En uygun arsayı önermem için {manque} belirtin.",
           "istenen alanı", "faaliyet türünü", " ve "),
    "ar": ("فهمت: تبحث عن أرض صناعية{lieu}. لاقتراح المقسم الأنسب، حدّد {manque}.", "المساحة المطلوبة", "نوع النشاط", " و"),
    "tn": ("فهمتك: تلوّج على أرض صناعية{lieu}. باش نقترحلك المقسم الأنسب، قلّي {manque}.", "المساحة اللي تحب عليها",
           "النشاط متاع المشروع", " و"),
    "tn_az": ("Fhemtek: tlawej 3la ardh sina3iya{lieu}. Bech n9ter7elek el ma9sem el ansab, 9olli {manque}.",
              "el mesa7a elli t7eb 3liha", "e-nachat mta3 el machrou3", " w "),
}


def _compris(a: Analyse, v: str) -> str | None:
    """Reformule la demande et nomme les informations manquantes (superficie, activité) — compréhension de l'intention."""
    manque_s, manque_a = not a.surface_m2, not a.secteur
    if not (manque_s or manque_a):
        return None
    from app.redaction.textes import _repli
    gabarit = next((_COMPRIS[x] for x in _repli(v) if x in _COMPRIS), _COMPRIS["fr"])
    phrase, mot_s, mot_a, et = gabarit
    manque = et.join(m for m, ok in ((mot_s, manque_s), (mot_a, manque_a)) if ok)
    lieu = _lieu_texte(a, v) if (a.gouvernorats or a.zones) else ""
    return phrase.format(lieu=f" — {lieu}" if lieu else "", manque=manque)


_NOTE = {"fr": "✔️ C'est noté : {nouveau} au lieu de {ancien}.", "en": "✔️ Noted: {nouveau} instead of {ancien}.",
         "de": "✔️ Notiert: {nouveau} statt {ancien}.", "tr": "✔️ Not edildi: {ancien} yerine {nouveau}.",
         "ar": "✔️ تم: {nouveau} بدلا من {ancien}.", "tn": "✔️ مريقل: {nouveau} في بلاصة {ancien}.",
         "tn_az": "✔️ Mrigel: {nouveau} fi blaset {ancien}."}


def _correction(a: Analyse, v: str) -> str | None:
    """Le visiteur change la superficie ou le lieu demandés : on le confirme explicitement (fluidité)."""
    from app.nlp.comprehension import extraire
    from app.redaction.textes import _repli
    precedents = [m["content"] for m in (getattr(a, "historique", None) or []) if m.get("role") == "user"][-4:]
    if not precedents:
        return None
    passe = [extraire(x, a.lang) for x in reversed(precedents)]
    gabarit = next((_NOTE[x] for x in _repli(v) if x in _NOTE), _NOTE["fr"])
    ancienne_s = next((e["surface_m2"] for e in passe if e.get("surface_m2")), None)
    if a.surface_m2 and "surface_m2" not in a.depuis_contexte and ancienne_s and ancienne_s != a.surface_m2:
        return gabarit.format(nouveau=f"{nombre(a.surface_m2, v)} m²", ancien=f"{nombre(ancienne_s, v)} m²")
    ancien_g = next((e["gouvernorats"] for e in passe if e.get("gouvernorats")), None)
    if a.gouvernorats and "gouvernorats" not in a.depuis_contexte and ancien_g and set(ancien_g) != set(a.gouvernorats):
        noms = lambda ids: ", ".join(GOUVERNORATS.get(g, ("?", "?"))[1 if v in ("ar", "tn", "dz", "ly") else 0] for g in ids)  # noqa: E731
        return gabarit.format(nouveau=noms(a.gouvernorats), ancien=noms(ancien_g))
    return None


def _fin_recherche(lignes: list[str], res: list, a: Analyse, v: str) -> Reponse:
    note = _correction(a, v)
    deja = any("J'ai compris" in m.get("content", "") or "Understood:" in m.get("content", "") or "فهمت" in m.get("content", "")
               or "Fhemtek" in m.get("content", "") or "Verstanden:" in m.get("content", "") or "Anladım" in m.get("content", "")
               for m in (getattr(a, "historique", None) or []) if m.get("role") == "assistant")
    compris = None if deja else _compris(a, v)  # la reformulation n'est faite qu'une fois par conversation
    for x in (compris, note):
        if x:
            lignes.insert(0, x + "\n")
    zones = list(dict.fromkeys(r.zone.id for r in res))
    dr = [referentiel().zones[z] for z in zones if referentiel().zones[z].dev_regional]
    if dr:
        lignes.append("\n" + t("dr_note", v, zones=", ".join(
            f"{z.nom} — {t('zone_dr', v, g=z.groupe)}" if z.groupe else z.nom for z in dr)))
    lignes.append("\n" + t("avertissement_prix", v))
    lignes.append("\n" + t("proposer_pieces", v))
    lignes.append(_choix(t("choix_demande", v), t("choix_pieces", v), t("choix_avantages", v)))
    if not a.surface_m2:
        lignes.append("\n" + t("question_surface", v) + "\n" + _choix_surfaces(v))
    return Reponse("\n".join(lignes), "lots", action=f"ouvrir_zone:{zones[0]}" if len(zones) == 1 else None)


def comparaison(a: Analyse, v: str) -> Reponse:
    moins_cher = "Acte/comparer" in a.concepts and len(a.zones) < 2
    if a.surface_m2 or moins_cher:
        return recherche_terrain(a, v, moins_cher=True)
    zones = outils.zones_ciblees(a.gouvernorats, a.zones)
    zones = sorted((z for z in zones if z.lots_disponibles), key=lambda z: (z.prix_m2 or 10**6))[:6]
    if not zones:
        return Reponse(f"{t('aucun_lot', v)}\n\n{_contact(v)}", "zone")
    return Reponse("\n\n".join(_resume_zone(z, v) for z in zones) + "\n\n" + t("avertissement_prix", v), "zone")


def _resume_zone(z: Zone, v: str) -> str:
    l = [f"{_zone_tag(z)} — {t('zone_gouv', v, gouv=_gouv(z, v))}", t("zone_prix", v, prix=_prix(z, v)),
         t("zone_dispo", v, n=len(z.lots_disponibles), surface=nombre(z.surface_disponible, v)),
         t("zone_dr", v, g=z.groupe) if z.dev_regional and z.groupe else t("zone_littoral", v)]
    acces = [f"{t('c_' + c, v)} {t('a_km', v, km=nombre(z.commodites[c][1], v))}"
             for c in ("port", "aeroport", "autoroute", "gare") if c in z.commodites and z.commodites[c][1]]
    if acces:
        l.append(f"{t('zone_acces', v)} : " + " ; ".join(acces))
    return "\n".join(l)


def fiche_zone(a: Analyse, v: str) -> Reponse:
    z = referentiel().zones[a.zones[0]]
    msg = _resume_zone(z, v)
    docs = [d for d in z.documents if d[0] in ("cahier_charges", "plan_lotissement")]
    if docs:
        base = get_settings().documents_base_url
        msg += f"\n{t('zone_docs', v)} :\n" + "\n".join(f"[[PDF:{base}{d[1]}:{d[2]}]]" for d in docs)
    msg += "\n\n" + t("avertissement_prix", v) + "\n" + _choix(t("choix_pieces", v), t("choix_avantages", v))
    return Reponse(msg, "zone", action=f"ouvrir_zone:{z.id}")


def recherche_proximite(a: Analyse, v: str) -> Reponse:
    c = a.commodite or "port"
    res = outils.zones_proches(c, a.gouvernorats)
    if not res:
        return Reponse(f"{t('aucun_lot', v)}\n\n{_contact(v)}", "proximite")
    lignes = [t("proximite_entete", v, commodite=t("c_" + c, v))]
    for z, libelle, km in res:
        lignes.append(f"- {_zone_tag(z)} ({_gouv(z, v)}) — {libelle} {t('a_km', v, km=nombre(km, v))} — "
                      f"{t('lots_dispo_n', v, n=len(z.lots_disponibles))} — {_prix(z, v)}")
    lignes.append("\n" + t("avertissement_prix", v))
    lignes.append("\n" + t("question_surface", v) + "\n" + _choix_surfaces(v))
    return Reponse("\n".join(lignes), "proximite")


def incitations(a: Analyse, v: str) -> Reponse:
    lignes, faits = [], []
    if "fonds_propres" in a.themes and not (a.gouvernorats or a.zones):
        fp = regles.FONDS_PROPRES
        return Reponse(t("fonds_propres", v, min=fp["minimum_pct"], petit=fp["petit_projet_pct"],
                         seuil=fp["seuil_petit_projet_mdt"]) + f"\n\n{t('source', v)} : "
                       f"{regles.SOURCES['apii_declaration'][0]} — {regles.SOURCES['apii_declaration'][1]}", "connaissance")
    zones = outils.zones_ciblees(a.gouvernorats, a.zones) if (a.gouvernorats or a.zones) else []
    groupes_vus = set()
    if (a.gouvernorats or a.zones) and not zones:
        lignes.append(t("aucune_zone_lieu", v, lieu=_lieu_texte(a, v)))  # ex. Gafsa : pas de réponse générique muette
    if zones:
        for z in zones:
            inc = outils.incitations_zone(z)
            cle = z.groupe if inc else "littoral"
            if cle in groupes_vus:
                continue
            groupes_vus.add(cle)
            noms = ", ".join(_zone_tag(x) for x in zones if (x.groupe if outils.incitations_zone(x) else "littoral") == cle)
            if inc:
                lignes.append(f"{noms}\n" + t("dr_incitations", v, g=z.groupe, p=inc["prime_investissement_pct"],
                                                 pl=nombre(inc["prime_plafond_mdt"], v), i=inc["infrastructure_pct"],
                                                 ip=nombre(inc["infrastructure_plafond_mdt"], v),
                                                 tx=regles.IS_APRES_EXONERATION_PCT, cn=inc["exoneration_cnss_ans"],
                                                 **{"is": inc["exoneration_is_ans"]}))
            else:
                lignes.append(f"{noms}\n" + t("littoral_incitations", v))
    else:
        g1, g2 = regles.INCITATIONS_DR[1], regles.INCITATIONS_DR[2]
        z2 = sorted((z for z in referentiel().zones.values() if z.groupe == 2 and z.lots_disponibles),
                    key=lambda z: -len(z.lots_disponibles))[:6]
        lignes.append(t("meilleures_incitations", v, p1=g1["prime_investissement_pct"], p2=g2["prime_investissement_pct"],
                        i1=g1["infrastructure_pct"], i2=g2["infrastructure_pct"], is1=g1["exoneration_is_ans"],
                        is2=g2["exoneration_is_ans"]) + "\n" + "\n".join(
            f"- {_zone_tag(z)} ({_gouv(z, v)}) — {t('lots_dispo_n', v, n=len(z.lots_disponibles))} — {_prix(z, v)}" for z in z2))
    lignes += _conseils_secteur(a, v)
    fp = regles.FONDS_PROPRES
    lignes.append(t("fonds_propres", v, min=fp["minimum_pct"], petit=fp["petit_projet_pct"], seuil=fp["seuil_petit_projet_mdt"]))
    src = regles.SOURCES["tia_incitations"]
    lignes.append(f"{t('source', v)} : {src[0]} — {src[1]} ; APII — décret n° 2024-182.")
    if not zones:
        lignes.append(t("question_lieu", v) + "\n" + _choix_gouvernorats(v))
    return Reponse("\n\n".join(lignes), "connaissance", faits=faits)


def _conseils_secteur(a: Analyse, v: str) -> list[str]:
    out = []
    if a.secteur in regles.SECTEURS_PRIORITAIRES:
        out.append(t("secteur_prioritaire", v, libelle=regles.SECTEURS_PRIORITAIRES[a.secteur]))
    if a.secteur in regles.EXCLUES_DR:
        out.append(t("secteur_exclu_dr", v, libelle=regles.EXCLUES_DR[a.secteur]))
    inv_mdt = a.budget_dt / 1e6 if a.budget_dt else None
    sigle = regles.organisme_competent(a.secteur, inv_mdt)
    nom, url = regles.ORGANISMES[sigle]
    out.append(t("organisme", v, sigle=sigle, nom=nom, url=f" ({url})" if url else ""))
    return out


def _nom_concept(concept: str, v: str) -> str:
    """Libellé d'un concept dans la langue du visiteur, lu dans l'ontologie (rdfs:label avec balise de langue)."""
    from app.semantique.ontologie import TAG_VARIANTE
    from app.semantique.raisonnement import labels
    lab = labels(concept)
    for tag in (TAG_VARIANTE.get(v, v), "ar" if v in ("tn", "dz", "ly") else "", "fr"):
        if lab.get(tag):
            return lab[tag][0]
    return concept.split("/")[-1]


def _pourquoi(a: Analyse, v: str, conseil) -> str | None:
    """BF20 : la chaîne de raisonnement de l'ontologie, en clair."""
    if not a.secteur or not conseil.organisme:
        return None
    parts = [t("pq_organisme", v, secteur=_nom_concept(a.secteur, v), org=conseil.organisme)]
    if conseil.prioritaire:
        parts.append(t("pq_prioritaire", v))
    if conseil.exclu_dr:
        parts.append(t("pq_exclu", v))
    if conseil.commodites and not a.commodite:
        parts.append(t("pq_commodite", v, commodite=t("c_" + conseil.commodites[0], v)))
    return t("pourquoi", v, chaine=" ; ".join(parts))


def qualification_projet(a: Analyse, v: str) -> Reponse:
    lignes = [t("projet_intro", v)]
    from app.semantique.raisonnement import conseil_secteur
    conseil = conseil_secteur(a.secteur) if a.secteur else None
    commodite = a.commodite or (conseil.commodites[0] if conseil and conseil.commodites else None)
    if a.gouvernorats or a.zones or a.surface_m2 or commodite:
        res, _ = outils.rechercher_lots(a.gouvernorats, a.zones, a.surface_m2, a.budget_dt, commodite, limite=4)
        if res:
            critere = ", ".join(x for x in (t("environ_m2", v, surface=nombre(a.surface_m2, v)) if a.surface_m2 else "",
                                            _lieu_texte(a, v)) if x)
            bloc = [t("lots_entete", v, critere=critere)]
            for r in res:
                km = r.zone.commodites.get(commodite, ("", None))[1] if commodite else None
                extra = f" — {t('c_' + commodite, v)} {t('a_km', v, km=nombre(km, v))}" if km is not None else ""
                bloc.append(f"- [[LOT:{r.lot.id}:Lot {r.lot.numero}]] — {nombre(r.lot.surface, v)} m² — "
                            f"{_zone_tag(r.zone)} ({_gouv(r.zone, v)}) — {_prix(r.zone, v)}{extra}")
            lignes.append("\n".join(bloc))
            dr = []
            for z in {r.zone.id: r.zone for r in res}.values():
                inc = outils.incitations_zone(z)
                if inc:
                    dr.append(f"- {_zone_tag(z)} — {t('zone_dr', v, g=z.groupe)} : " + t(
                        "prime_courte", v, p=inc["prime_investissement_pct"], pl=nombre(inc["prime_plafond_mdt"], v)))
            if dr:
                lignes.append("\n".join(dr))
    lignes += _conseils_secteur(a, v)
    pq = _pourquoi(a, v, conseil) if conseil else None
    if pq:
        lignes.append(pq)
    sigle = regles.organisme_competent(a.secteur, a.budget_dt / 1e6 if a.budget_dt else None)
    lignes.append(t("etapes_suivantes", v, org=sigle))
    lignes.append(t("avertissement_prix", v))
    lignes.append(_choix(t("choix_etude", v)))
    if not (a.gouvernorats or a.zones):
        lignes.append(t("question_lieu", v) + "\n" + _choix_gouvernorats(v))
    elif not a.surface_m2:
        lignes.append(t("question_surface", v) + "\n" + _choix_surfaces(v))
    else:
        lignes.append(t("proposer_pieces", v) + "\n" + _choix(t("choix_demande", v), t("choix_pieces", v),
                                                             t("choix_avantages", v)))
    return Reponse("\n\n".join(lignes), "lots")


def _type_zone(a: Analyse) -> str | None:
    if "developpement_regional" in a.themes:
        return "dr"
    if "littoral" in a.themes:
        return "littoral"
    zones = outils.zones_ciblees(a.gouvernorats, a.zones) if (a.gouvernorats or a.zones) else []
    if not zones:
        return None
    types = {"dr" if z.dev_regional else "littoral" for z in zones}
    return types.pop() if len(types) == 1 else None


def _delais(type_zone: str | None, v: str) -> str:
    d = regles.DELAIS
    l = [t("delais_titre", v)]
    if type_zone in (None, "dr"):
        l.append("- " + t("delai_paiement_dr", v, mois=d["paiement_dr_mois"]))
    if type_zone in (None, "littoral"):
        l.append("- " + t("delai_paiement_littoral", v, jours=d["paiement_littoral_jours"]))
    l.append("- " + t("delais_suite", v, cloture=d["cloture_mois"], construction=d["construction_mois"],
                      production=d["production_ans"]))
    return "\n".join(l)


# Boutons « type de zone » : les pièces et délais diffèrent ; un clic n'affiche que la liste utile.
_CHOIX_ZONE = {
    "dr": {"fr": "Zone de développement régional", "en": "Regional development zone", "de": "Regionale Entwicklungszone",
           "tr": "Bölgesel kalkınma bölgesi", "ar": "منطقة تنمية جهوية", "tn": "منطقة تنمية جهوية",
           "tn_az": "Mante9a tanmiya jihawiya"},
    "littoral": {"fr": "Zone littorale ou Grand Tunis", "en": "Coastal zone or Greater Tunis", "de": "Küstenzone oder Groß-Tunis",
                 "tr": "Kıyı bölgesi veya Büyük Tunus", "ar": "منطقة ساحلية أو تونس الكبرى", "tn": "منطقة ساحلية ولا تونس الكبرى",
                 "tn_az": "Mante9a sa7iliya walla Tounes el kobra"},
}
_QUEL_TYPE = {
    "fr": "Les pièces et les délais dépendent du type de zone. Pour n'afficher que la liste utile, où se situe votre projet ? "
          "Voici en attendant les deux listes officielles :",
    "en": "Documents and deadlines depend on the type of zone. Where is your project? Meanwhile, here are both official lists:",
    "de": "Unterlagen und Fristen hängen von der Art der Zone ab. Wo liegt Ihr Projekt? Hier vorerst beide offiziellen Listen:",
    "tr": "Belgeler ve süreler bölge türüne bağlıdır. Projeniz nerede? Şimdilik iki resmî liste:",
    "ar": "تختلف الوثائق والآجال حسب نوع المنطقة. أين يقع مشروعك؟ في الأثناء، هذه القائمتان الرسميتان:",
    "tn": "الوثائق والآجال يتبدلو حسب نوع المنطقة. وين باش يكون مشروعك؟ هاو القائمتين الرسميين في الأثناء:",
    "tn_az": "El watha2e9 wel ajel yetbadlou 7asb naw3 el mante9a. Win bech ykoun machrou3ek? Hethom el 9a2imtin er-rasmiyin:",
}


def _libelle_zone(type_: str, v: str) -> str:
    from app.redaction.textes import _repli
    return next((_CHOIX_ZONE[type_][x] for x in _repli(v) if x in _CHOIX_ZONE[type_]), _CHOIX_ZONE[type_]["fr"])


def procedure_acquisition(a: Analyse, v: str) -> Reponse:
    type_zone = _type_zone(a)
    themes = set(a.themes) or {"documents", "delais"}
    choix_ids = []
    if "documents" in themes:
        choix_ids += [14] if type_zone == "dr" else [17] if type_zone == "littoral" else [14, 17]
    if "conditions" in themes:
        choix_ids += [13] if type_zone == "dr" else [15] if type_zone == "littoral" else [13, 15]
    if "etapes" in themes:
        choix_ids += [16]
    blocs, faits = [], []
    for cid in dict.fromkeys(choix_ids):
        doc = outils.connaissance(cid)
        if doc:
            corps, src = _sans_source(doc.texte)
            texte, _ = _officiel(corps, v)
            blocs.append(f"{texte}\n({t('source', v)} : {src or doc.source})")
            faits.append(corps)
    if "delais" in themes or "etapes" in themes or not blocs:
        blocs.append(_delais(type_zone, v))
    blocs.append(t("fait_foi", v))
    if type_zone is None and len(set(choix_ids)) > 1:
        # Deux listes faute de lieu : on le dit d'abord, et deux boutons ne gardent ensuite que la liste utile.
        from app.redaction.textes import _repli
        blocs.insert(0, next((_QUEL_TYPE[x] for x in _repli(v) if x in _QUEL_TYPE), _QUEL_TYPE["fr"]))
        blocs.append(_choix(_libelle_zone("dr", v), _libelle_zone("littoral", v)))
    return Reponse("\n\n".join(blocs), "connaissance", faits=faits, ref=f"K{choix_ids[0]}" if choix_ids else None)


def service_afi(a: Analyse, v: str, services: list[str] | None = None) -> Reponse:
    services = [s for s in (services or a.services) if s != "acquisition"]
    if "mainlevee" in services and "hypotheque" in services:  # « mortgage release » : la mainlevée, pas l'hypothèque
        services.remove("hypotheque")
    services = services[:2]
    if not services:
        return procedure_acquisition(a, v)
    blocs, faits = [], []
    for s in services:
        info = regles.SERVICES[s]
        entete = [f"**{nom_service(s, v)}**"]
        if info["frais_dt"]:
            entete.append(t("frais_par_copie" if s == "copie_conforme" else "frais", v, frais=info["frais_dt"]))
        if s not in ("enchere",):
            entete.append(t("depot", v))
        corps_total = []
        for cid in info["connaissances"]:
            doc = outils.connaissance(cid)
            if doc:
                corps, src = _sans_source(doc.texte)
                corps_total.append(corps)
                faits.append(corps)
        texte = "\n\n".join(_officiel(c, v)[0] for c in corps_total)  # fiche par fiche : chacune a sa traduction
        src = regles.SOURCES["afi_services"]
        blocs.append("\n".join(entete) + f"\n\n{t('texte_officiel', v)}\n{texte}\n\n{t('source', v)} : {src[0]} — {src[1]}")
    premier = regles.SERVICES[services[0]]["connaissances"]
    return Reponse("\n\n".join(blocs), "service", faits=faits,
                   ref=f"K{premier[0]}" if isinstance(premier, list) and premier else None)


def choix_service(a: Analyse, v: str) -> Reponse:
    candidats = SERVICES_BANQUE if "Banque" in a.concepts else SERVICES_DOCUMENT
    return Reponse(f"{t('choix_service_question', v)}\n" + _choix(*(nom_service(s, v) for s in candidats), t("autre_besoin", v)),
                   "base")


def reglementation(a: Analyse, v: str) -> Reponse:
    requete = " ".join(EXPANSION_FR.get(f"Theme/{th}", "") for th in a.themes)
    precis = " ".join(FORME_FR.get(normalise(a.concepts.get(f"Theme/{th}", "")), "") for th in a.themes).strip()
    if precis:  # un terme précis (COS, hauteur…) prime sur le thème général : on le répète pour le pondérer
        requete = f"{precis} {precis} {requete}"
    if a.secteur:
        requete += " " + EXPANSION_FR.get(a.secteur, "")
    if a.lang == "fr":
        requete += " " + a.texte
    zones_c = a.zones or ([x.id for x in outils.zones_ciblees(a.gouvernorats, [])] if a.gouvernorats else [])
    avec_cahier = [z for z in zones_c if z in zones_avec_cahier()]
    blocs, faits, ref = [], [], None
    if avec_cahier:
        z = avec_cahier[0]
        nom = referentiel().zones[z].nom if z in referentiel().zones else str(z)
        blocs.append(t("reglementation_entete", v, zone=nom))
        for _, doc in outils.articles_cahier(z, requete, k=2):
            extrait = doc.texte[:900] + ("…" if len(doc.texte) > 900 else "")
            texte, _ = _officiel(extrait, v)
            blocs.append(f"{texte}\n({t('source', v)} : {doc.source})")
            faits.append(extrait)
            ref = ref or doc.id
    else:
        cid = 88 if "obligations" in a.themes else 90 if "reseaux" in a.themes else 89  # 89 : zoning, activités interdites
        doc = outils.connaissance(cid)
        corps, src = _sans_source(doc.texte)
        texte, _ = _officiel(corps, v)
        blocs += [t("reglementation_generale", v), f"{texte}\n({t('source', v)} : {src})"]
        faits.append(corps)
        ref = f"K{cid}"
        if not zones_c:
            blocs.append(t("choisir_zone_cahier", v))
    blocs.append(t("fait_foi", v))
    return Reponse("\n\n".join(blocs), "connaissance", faits=faits, ref=ref)


# Questions sur une personne (« qui est le directeur… », « comment s'appelle le ministre ») : Dalila n'a pas ces
# informations ; mieux vaut le dire et donner le contact que servir une fiche sans rapport.
_PERSONNE = re.compile(r"\bqui est (le|la|l')\s*(directeur|directrice|pdg|ministre|pr[ée]sident|responsable|chef|gouverneur)|"
                       r"comment s'?appelle|\bnom (du|de la|de l')\s*(directeur|directrice|pdg|ministre|pr[ée]sident|responsable)|"
                       r"\bwho is the (director|ceo|minister|president|head)|من هو (المدير|الرئيس|الوزير)", re.I)
_MOTS_VIDES = {"pour", "avec", "dans", "comment", "quel", "quelle", "quels", "quelles", "est", "sont", "faire", "faut",
               "plus", "moins", "tout", "tous", "cette", "votre", "notre", "mes", "vos", "nous", "vous", "elle", "elles",
               "afin", "entre", "chez", "sans", "sous", "leur", "leurs", "aussi", "bien", "tres", "peut", "peux", "veux",
               "voudrais", "donne", "donner", "prepare", "presente", "agence", "afi", "general", "generale"}


def _sens_plausible(question: str, doc_texte: str, score: float) -> bool:
    """Garde-fou de la recherche par le sens pour une question en français : près du seuil, au moins un mot
    porteur de sens de la question doit figurer dans la fiche (sinon c'est un faux ami)."""
    if score >= 0.65:
        return True
    mots = {m for m in re.findall(r"[a-z]{4,}", normalise(question)) if m not in _MOTS_VIDES}
    texte = normalise(doc_texte)
    return any(m[:6] in texte for m in mots)


def connaissance(a: Analyse, v: str) -> Reponse:
    if _PERSONNE.search(a.texte):
        return Reponse("", "secours")
    # « Banque » ne s'étend vers l'hypothèque que pour une demande de document (traitée par choix_service).
    requete = " ".join(EXPANSION_FR[c] for c in a.concepts if c in EXPANSION_FR and c != "Banque")
    if a.lang == "fr" or (a.script == "latin" and a.lang == "en" and not requete):
        requete = (requete + " " + a.texte).strip()
    # Par le sens (BF17) : la question brute dans sa langue ; pour l'arabizi, que le modèle lit mal, les concepts.
    question_sens = requete if (a.script == "arabizi" and requete) else a.texte
    trouve = outils.chercher_connaissance(requete) if requete else None
    if not trouve:
        trouve = outils.chercher_par_le_sens(question_sens, "connaissances")
        if trouve and a.lang == "fr" and not _sens_plausible(a.texte, trouve[1].texte, trouve[0]):
            trouve = None
    if trouve:
        corps, src = _sans_source(trouve[1].texte)
        texte, _ = _officiel(corps, v)
        return Reponse(f"{texte}\n\n({t('source', v)} : {src or trouve[1].source})", "connaissance", faits=[corps],
                       ref=trouve[1].id)
    trouve = (outils.chercher_source(requete) if requete else None) or \
        outils.chercher_par_le_sens(question_sens, "sources")
    if trouve:
        doc = trouve[1]
        extrait = doc.texte[:1200] + ("…" if len(doc.texte) > 1200 else "")
        texte, _ = _officiel(extrait, v)
        return Reponse(f"{texte}\n\n({t('source', v)} : {doc.source} — {doc.url})", "source", faits=[extrait],
                       ref=doc.id)
    return Reponse("", "secours")  # le pipeline rédige le message de secours (BF6)


# ---------------------------------------------------------------------------- phase 5 : voisinage, demande (BF11)
_LOT_NUM = re.compile(r"(?:\blot|\bplot|\bparcelle|\bgrundst\w*|\barsa\w*|مقسم|المقسم|ma9sem)\s*"
                      r"(?:n°|no\.?|num(?:[ée]ro)?|nummer|numara|عدد|رقم)?\s*([0-9]+(?::[0-9]+)?)", re.I)


def _dernier_message_dalila(a: Analyse) -> str:
    return next((m["content"] for m in reversed(getattr(a, "historique", None) or []) if m.get("role") == "assistant"), "")


def _lot_cible(a: Analyse):
    """Lot dont parle le visiteur : choisi sur la carte, « lot 15 » + zone, ou premier lot de la dernière réponse."""
    from app.metier import voisinage
    ctx = getattr(a, "contexte", None)
    m = _LOT_NUM.search(a.texte)
    if m:
        dernier = _dernier_message_dalila(a)
        zones = list(a.zones) or [z.id for g in a.gouvernorats for z in referentiel().zones_du_gouvernorat(g)] or \
            ([ctx.zone_id] if ctx and ctx.zone_id else []) or [int(z) for z in re.findall(r"\[\[ZONE:(\d+):", dernier)]
        for z in dict.fromkeys(zones):
            lc = voisinage.lot_par_numero(z, m.group(1))
            if lc:
                return lc
        # numéro cité dans la dernière réponse (« Lot 15 » d'une liste de lots)
        for lid, num in re.findall(r"\[\[LOT:(\d+):[^\]]*?(\d+(?::\d+)?)\]\]", dernier):
            if num == m.group(1):
                return voisinage.lot(int(lid))
    if ctx and ctx.lot_id:
        return voisinage.lot(ctx.lot_id)
    ids = re.findall(r"\[\[LOT:(\d+):", _dernier_message_dalila(a))
    return voisinage.lot(int(ids[0])) if ids else None


def _texte_voisinage(a: Analyse, v: str, lc) -> list[str]:
    from app.metier import voisinage
    zone = referentiel().zones.get(lc.zone_id)
    nom_zone = zone.nom if zone else str(lc.zone_id)
    lignes = [t("vois_entete", v, lot=f"[[LOT:{lc.lot_id}:Lot {lc.numero}]]", zone=nom_zone)]
    if not lc.points:
        return lignes + [t("vois_sans_contour", v)]
    dispo = {l.id for zz in referentiel().zones.values() for l in zz.lots_disponibles}
    secteur = (a.secteur or "").split("/")[-1] or None
    avis = voisinage.evaluer(lc, secteur, dispo)
    if avis.secteurs_voisins:
        liste = ", ".join(f"{nom_secteur(s, v)} ({n})" for s, n in sorted(avis.secteurs_voisins.items(), key=lambda x: -x[1]))
        lignes.append(t("vois_secteurs", v, liste=liste))
    if avis.inconnus:
        lignes.append(t("vois_inconnus", v, n=avis.inconnus))
    if not secteur:
        lignes.append(t("vois_sans_projet", v))
    elif avis.verdict == "deconseille":
        lignes.append(t("vois_deconseille", v, secteur=nom_secteur(secteur, v),
                        conflits=", ".join(nom_secteur(c, v) for c in avis.conflits)))
        if avis.alternative:
            lignes.append(t("vois_alternative", v, lot=f"[[LOT:{avis.alternative.lot_id}:Lot {avis.alternative.numero}]]",
                            surface=nombre(avis.alternative.surface, v)))
    elif avis.verdict == "compatible":
        lignes.append(t("vois_compatible", v, secteur=nom_secteur(secteur, v)))
    else:
        lignes.append(t("vois_insuffisant", v))
    lignes.append(t("vois_confidentialite", v))
    return lignes


def voisinage(a: Analyse, v: str) -> Reponse:
    """Activité des lots voisins et compatibilité avec le projet (diapositive 8) — jamais de nom d'entreprise."""
    lc = _lot_cible(a)
    if not lc:
        return Reponse(t("vois_quel_lot", v), "base")
    lignes = _texte_voisinage(a, v, lc)
    lignes.append(_choix(t("choix_demande", v)))
    return Reponse("\n".join(lignes), "lots", action=f"ouvrir_lot:{lc.lot_id}")


def demande_acquisition(a: Analyse, v: str) -> Reponse:
    """BF11 : récapitulatif prérempli à partir de la conversation ; confirmation explicite du visiteur."""
    from app import demandes
    lc = _lot_cible(a)
    zone_id = lc.zone_id if lc else (a.zones[0] if a.zones else None)
    zone = referentiel().zones.get(zone_id) if zone_id else None
    ctx = getattr(a, "contexte", None)
    d = demandes.enregistrer_brouillon(getattr(a, "session_id", None), a.lang, {
        "lot_id": lc.lot_id if lc else None, "zone_id": zone_id,
        "superficie": (lc.surface if lc and lc.surface else None) or (int(a.surface_m2) if a.surface_m2 else None),
        "secteur": (a.secteur or "").split("/")[-1] or None,
        "emplois": int(a.emplois) if a.emplois else None, "investissement": a.budget_dt},
        promoteur_id=ctx.promoteur_id if ctx else None)
    if d.get("lot_id") and not lc:
        from app.metier import voisinage as vz
        lc = vz.lot(d["lot_id"])
        zone = referentiel().zones.get(d["zone_id"]) if d.get("zone_id") else zone
    noms = t("dem_champs", v).split("|")
    manque = noms[6]
    valeurs = [
        f"[[LOT:{lc.lot_id}:Lot {lc.numero}]]" if lc else None,
        (_zone_tag(zone) + f" ({_gouv(zone, v)})") if zone else None,
        f"{nombre(d['superficie'], v)} m²" if d.get("superficie") else None,
        nom_secteur(d["secteur"], v) if d.get("secteur") else None,
        nombre(d["emplois"], v) if d.get("emplois") else None,
        f"{nombre(d['investissement'], v)} DT" if d.get("investissement") else None,
    ]
    lignes = [t("dem_entete", v)] + [f"- {n} : {val or '— ' + manque}" for n, val in zip(noms[:6], valeurs)]
    if lc and d.get("secteur"):
        lignes += [""] + _texte_voisinage(a, v, lc)[1:]
    lignes += ["", t("dem_modifier", v), t("dem_pieces", v),
               _choix(t("choix_confirmer_demande", v), t("choix_pieces", v))]
    return Reponse("\n".join(lignes), "base", action=f"demande_brouillon:{d['ref']}")


def demande_confirmer(a: Analyse, v: str) -> Reponse:
    from app import demandes
    d = demandes.confirmer(getattr(a, "session_id", None))
    if not d:
        return Reponse(t("dem_aucune", v) + "\n" + _choix(t("choix_demande", v)), "base")
    return Reponse(t("dem_confirmee", v, ref=d["ref"]) + "\n" + _choix(t("choix_pieces", v)), "base",
                   action=f"ouvrir_demande:{d['ref']}")


# ---------------------------------------------------------------------------- phase 5 : étude de projet guidée
def _boutons_etude(v: str) -> dict[str, str]:
    from app import etude
    cles = [k for q in etude.QUESTIONS for k in q.get("choix", [])] + ["choix_passer", "choix_arreter_etude"]
    return {normalise(t(k, v)): k for k in cles} | {normalise(txt): k for k in cles for txt in M[k].values()}


def dans_etude(a: Analyse) -> bool:
    """Le message répond-il à la question de l'étude en cours ? (sinon : question normale, l'étude reste en pause)"""
    if a.intention == "confidentialite":
        return False
    if normalise(a.texte) in _boutons_etude("fr"):
        return True
    return a.intention in ("secours", "hors_perimetre", "qualification_projet", "recherche_terrain", "peu_importe",
                           "merci", "salutation", "etude_projet") or len(a.texte.split()) <= 6


def _valeur_etude(cle: str, val, v: str) -> str | None:
    from app import etude
    if val in (None, ""):
        return None
    if cle == "secteur":
        return nom_secteur(val, v)
    if cle == "surface_m2":
        return f"{nombre(val, v)} m²"
    if cle == "gouvernorats":
        if val == "egal":
            return t("et_a_egal", v)
        return ", ".join(GOUVERNORATS.get(g, ("?", "?"))[1 if v in ("ar", "tn", "dz", "ly") else 0] for g in val)
    if cle == "emplois":
        return nombre(val, v)
    if cle == "budget_dt":
        return f"{nombre(val, v)} DT"
    if cle == "commodite":
        inv = {c: k for k, c in etude.COMMODITES.items() if c}
        return t(inv.get(val, "et_a_egal"), v) if val in inv or val == "egal" else str(val)
    return t(val, v) if val in M else str(val)


def lignes_etude(e: dict, v: str) -> list[tuple[str, str]]:
    from app import etude
    noms = t("et_champs", v).split("|")
    return [(noms[i], _valeur_etude(q["champ"], e["reponses"].get(q["champ"]), v) or noms[10])
            for i, q in enumerate(etude.QUESTIONS)]


def _question_etude(i: int, v: str) -> str:
    from app import etude
    q = etude.QUESTIONS[i]
    boutons = [t(k, v) for k in q.get("choix", [])]
    if q["cle"] == "lieu":
        ref = referentiel()
        top = sorted(GOUVERNORATS, key=lambda g: -sum(len(z.lots_disponibles) for z in ref.zones_du_gouvernorat(g)))[:5]
        boutons = [GOUVERNORATS[g][1 if v in ("ar", "tn", "dz", "ly") else 0] for g in top] + [t("et_a_egal", v)]
    return "\n".join([t("et_num", v, n=i + 1) + " " + t("et_q_" + q["cle"], v),
                      _choix(*boutons, t("choix_passer", v), t("choix_arreter_etude", v))])


def _completer_etude(e: dict, a: Analyse) -> None:
    """Toute information reconnue dans le message (et pas reprise de l'historique) remplit les questions concernées."""
    for champ in ("secteur", "surface_m2", "gouvernorats", "emplois", "budget_dt", "commodite"):
        val = getattr(a, champ)
        if val and champ not in a.depuis_contexte and champ not in e["reponses"]:
            e["reponses"][champ] = val.split("/")[-1] if champ == "secteur" else val


def _synthese_etude(e: dict, a: Analyse, v: str) -> str:
    from dataclasses import replace
    r = e["reponses"]
    secteur = r.get("secteur")
    connu = secteur in SECTEURS_NOMS
    a2 = replace(a, secteur=f"Secteur/{secteur}" if connu else None, surface_m2=r.get("surface_m2"),
                 gouvernorats=r["gouvernorats"] if isinstance(r.get("gouvernorats"), list) else [], zones=[],
                 budget_dt=r.get("budget_dt"), emplois=r.get("emplois"),
                 commodite=r.get("commodite") if r.get("commodite") not in (None, "egal") else None, depuis_contexte=[])
    corps = qualification_projet(a2, v).message
    corps = "\n".join(l for l in corps.split("\n") if not l.startswith("[[CHOIX:"))
    # retirer la relance finale de qualification_projet (question de lieu / superficie / pièces)
    for cle in ("question_lieu", "question_surface", "proposer_pieces"):
        corps = corps.replace(t(cle, v), "").rstrip()
    blocs = [corps]
    if r.get("marche") == "et_m_export":
        blocs.append(t("et_export", v))
    lot = re.search(r"\[\[LOT:(\d+):", corps)
    if lot and connu:
        from app.metier import voisinage as vz
        lc = vz.lot(int(lot.group(1)))
        if lc:
            blocs.append("\n".join(_texte_voisinage(a2, v, lc)))
    return "\n\n".join(b for b in blocs if b.strip())


def etude_projet(a: Analyse, v: str) -> Reponse:
    """Étude guidée : 10 questions une à une, puis synthèse (lots, primes, organisme, voisinage) et PDF."""
    from app import etude
    sid = getattr(a, "session_id", None)
    e = etude.en_cours(sid)
    btn = _boutons_etude(v)
    cle_btn = btn.get(normalise(a.texte))
    if e is None:
        ctx = getattr(a, "contexte", None)
        e = etude.commencer(sid, v, promoteur_id=ctx.promoteur_id if ctx else None)
        _completer_etude(e, a)
        entete = [t("et_intro", v)]
    else:
        e["lang"] = v
        if cle_btn == "choix_arreter_etude":
            etude.enregistrer(e, "abandonnee")
            return Reponse(t("et_arretee", v) + "\n" + _choix(t("choix_etude", v)), "base")
        entete = []
        i = etude.prochaine(e)
        if i is not None:
            champ = etude.QUESTIONS[i]["champ"]
            if cle_btn == "choix_passer":
                e["reponses"][champ] = None
            else:
                if champ == "gouvernorats" and (cle_btn == "et_a_egal" or a.intention == "peu_importe"):
                    val = "egal"
                else:
                    val = etude.lire_reponse(i, a, btn)
                if val in (None, "", []):
                    etude.enregistrer(e)
                    return Reponse(t("et_pas_compris", v) + "\n\n" + _question_etude(i, v), "base")
                e["reponses"][champ] = val.split("/")[-1] if champ == "secteur" and isinstance(val, str) else val
                if not cle_btn:
                    _completer_etude(e, a)
            e["etape"] = i + 1
    j = etude.prochaine(e)
    if j is not None:
        e["etape"] = j
        etude.enregistrer(e)
        return Reponse("\n\n".join(entete + [_question_etude(j, v)]), "base", action=f"etude:{e['ref']}")
    synthese = _synthese_etude(e, a, v)
    etude.enregistrer(e, "terminee", synthese)
    recap = "\n".join(f"- {k} : {val}" for k, val in lignes_etude(e, v))
    msg = "\n\n".join([t("et_fin", v), recap, synthese, f"[[PDF:/etude/{e['ref']}.pdf:{t('et_pdf', v)}]]",
                        _choix(t("choix_demande", v), t("choix_pieces", v), t("choix_avantages", v))])
    return Reponse(msg, "lots", action=f"etude_terminee:{e['ref']}")


def suivi_dossier(a: Analyse, v: str) -> Reponse:
    """Promoteur qui demande où en est son dossier : Dalila n'a pas accès aux dossiers de l'AFI (données personnelles).
    Connecté (contexte.promoteur_id envoyé par Laravel) : on renvoie vers « Mes dossiers » ; sinon vers l'espace promoteur.
    Seules les demandes préparées dans cette conversation sont rappelées."""
    from app import demandes
    ctx = getattr(a, "contexte", None)
    lignes = [t("suivi_connecte" if ctx and ctx.promoteur_id else "suivi_anonyme", v)]
    sid = getattr(a, "session_id", None)
    # Connecté : toutes ses demandes préparées avec Dalila ; sinon celles de cette conversation.
    liste = demandes.lister(promoteur_id=ctx.promoteur_id) if ctx and ctx.promoteur_id else \
        [d for d in demandes.lister() if sid and d["session_id"] == sid]
    for d in liste[:5]:
        lignes.append(t("suivi_demande_ici", v, ref=d["ref"], statut=t("statut_" + d["statut"], v)))
    if ctx and ctx.promoteur_id:
        lignes.append(_choix(t("choix_reprendre", v)))
    return Reponse("\n".join(lignes), "base")


def reprendre_projet(a: Analyse, v: str) -> Reponse:
    """Promoteur connecté : reprend son projet d'une visite à l'autre (mémoire, étude, demandes) — cas d'usage 10."""
    from app import demandes, etude, promoteur
    ctx = getattr(a, "contexte", None)
    pid = ctx.promoteur_id if ctx else None
    if not pid:
        return Reponse(t("reprise_connexion", v) + "\n" + _choix(t("choix_etude", v)), "base")
    sid = getattr(a, "session_id", None)
    e = etude.derniere_du_promoteur(pid)
    if e and e["statut"] == "en_cours" and sid:
        etude.rattacher(e["ref"], sid)
        i = etude.prochaine(e)
        if i is not None:
            return Reponse(t("reprise_etude_en_cours", v) + "\n\n" + _question_etude(i, v), "base",
                           action=f"etude:{e['ref']}")
    mem = promoteur.memoire(pid)
    lignes = []
    noms = t("et_champs", v).split("|")
    projet = [(noms[0], _valeur_etude("secteur", mem.get("secteur"), v)),
              (noms[2], _valeur_etude("gouvernorats", mem.get("gouvernorats"), v)),
              (noms[1], _valeur_etude("surface_m2", mem.get("surface_m2"), v)),
              (noms[3], _valeur_etude("emplois", mem.get("emplois"), v)),
              (noms[4], _valeur_etude("budget_dt", mem.get("budget_dt"), v))]
    projet = [(k, val) for k, val in projet if val]
    if mem.get("lot_id"):
        from app.metier import voisinage as vz
        lc = vz.lot(mem["lot_id"])
        if lc:
            projet.append((t("dem_champs", v).split("|")[0], f"[[LOT:{lc.lot_id}:Lot {lc.numero}]]"))
    if projet:
        lignes += [t("reprise_projet", v)] + [f"- {k} : {val}" for k, val in projet]
    if e and e["statut"] == "terminee":
        lignes += ["", t("reprise_etude_finie", v), f"[[PDF:/etude/{e['ref']}.pdf:{t('et_pdf', v)}]]"]
    for d in demandes.lister(promoteur_id=pid)[:3]:
        lignes.append(t("suivi_demande_ici", v, ref=d["ref"], statut=t("statut_" + d["statut"], v)))
    if not lignes:
        return Reponse(t("reprise_rien", v) + "\n" + _choix(t("choix_etude", v)), "base")
    lignes.append(_choix(t("choix_demande", v), t("choix_etude", v)))
    return Reponse("\n".join(lignes), "base")


def favoris(a: Analyse, v: str) -> Reponse:
    """Promoteur connecté : ses lots favoris (identifiants envoyés par Laravel dans contexte.favoris), avec leur état."""
    from app.metier import voisinage as vz
    ctx = getattr(a, "contexte", None)
    ids = list(dict.fromkeys(ctx.favoris))[:10] if ctx and ctx.favoris else []
    if not ids:
        return Reponse(t("fav_aucun", v), "base")
    dispo = {l.id for zz in referentiel().zones.values() for l in zz.lots_disponibles}
    lignes = [t("fav_liste", v)]
    for i in ids:
        lc = vz.lot(i)
        if not lc:
            continue
        zone = referentiel().zones.get(lc.zone_id)
        surf = f", {nombre(lc.surface, v)} m²" if lc.surface else ""
        lignes.append(f"- [[LOT:{lc.lot_id}:Lot {lc.numero}]] — {_zone_tag(zone) if zone else lc.zone_id}{surf} — "
                      + t("fav_dispo" if lc.lot_id in dispo else "fav_pris", v))
    lignes.append(_choix(t("choix_voisinage", v), t("choix_demande", v)))
    return Reponse("\n".join(lignes), "lots")


def hors_perimetre(a: Analyse, v: str) -> Reponse:
    """Aucun mot du métier. Si ce n'est pas un sujet manifestement étranger (météo, sport…), on cherche quand même
    dans les fiches et les sources (seuils de couverture) ; sinon le pipeline répond « pas conçue pour ça » + contact."""
    if "HorsSujet" not in a.concepts:
        rep = connaissance(a, v)  # fiches validées puis sources configurées, avec leurs seuils de couverture
        if rep.source != "secours":
            a.intention = "connaissance"
            return rep
    return Reponse("", "secours")


HANDLERS = {
    "confidentialite": confidentialite, "salutation": salutation, "merci": merci, "contact": contact, "service_afi": service_afi,
    "choix_service": choix_service, "incitations": incitations, "reglementation": reglementation,
    "recherche_proximite": recherche_proximite, "recherche_terrain": recherche_terrain, "comparaison": comparaison,
    "qualification_projet": qualification_projet, "procedure_acquisition": procedure_acquisition,
    "fiche_zone": fiche_zone, "connaissance": connaissance, "hors_perimetre": hors_perimetre,
    "voisinage": voisinage, "demande_acquisition": demande_acquisition, "demande_confirmer": demande_confirmer,
    "etude_projet": etude_projet, "suivi_dossier": suivi_dossier, "favoris": favoris, "reprendre_projet": reprendre_projet,
    "service_non_couvert": lambda a, v: Reponse("", "secours"),  # BF24 : texte et contact dans reponse_secours
}


# ---------------------------------------------------------------------------- réponses aux boutons [[CHOIX:…]]
def _index_choix() -> dict[str, tuple[str, dict]]:
    idx: dict[str, tuple[str, dict]] = {}
    for cle, action in (("choix_pieces", ("procedure_acquisition", {"themes": ["documents", "delais"]})),
                        ("choix_avantages", ("incitations", {})),
                        ("autre_besoin", ("contact", {})),
                        ("peu_importe", ("peu_importe", {})),
                        ("choix_demande", ("demande_acquisition", {})),
                        ("choix_confirmer_demande", ("demande_confirmer", {})),
                        ("choix_voisinage", ("voisinage", {})),
                        ("choix_etude", ("etude_projet", {})),
                        ("choix_reprendre", ("reprendre_projet", {}))):
        for txt in M[cle].values():
            idx[normalise(txt)] = action
    for s, noms in SERVICES_NOMS.items():
        for txt in noms.values():
            idx[normalise(txt)] = ("service_afi", {"services": [s]})
    for type_, theme in (("dr", "developpement_regional"), ("littoral", "littoral")):
        for txt in _CHOIX_ZONE[type_].values():
            idx[normalise(txt)] = ("procedure_acquisition", {"themes": ["documents", "delais", theme]})
    return idx


_CHOIX = _index_choix()


def action_choix(texte: str) -> tuple[str, dict] | None:
    return _CHOIX.get(normalise(texte))
