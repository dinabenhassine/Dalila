"""Requêtes SPARQL 1.1 et raisonnement OWL sur l'ontologie (BF19, BF20, BNF19).

- `conseil_secteur` : relie un secteur à son organisme, à ses incitations (ou exclusions) et aux commodités utiles,
  avec la chaîne d'explication (« pourquoi ») — BF20.
- `verifier_coherence` : applique le raisonneur OWL RL (owlrl) et renvoie les incohérences — BNF19, et contrôle
  automatique de ce qui est appris (BF19, phase 4).
- `REQUETES_TEST` : une requête par famille de concepts (critère de recette de BNF19).
"""
from dataclasses import dataclass, field

import owlrl
from rdflib import Graph, Literal, URIRef

from app.semantique.ontologie import AFI, graphe, uri

PREFIXES = """PREFIX afi: <https://www.afi.nat.tn/ontologie#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX owl: <http://www.w3.org/2002/07/owl#>
"""

REQUETES_TEST = {
    "Lieu": "SELECT ?z WHERE { ?z a afi:ZoneIndustrielle ; afi:situeDans ?g . ?g a afi:Gouvernorat }",
    "Lot": "SELECT ?l WHERE { ?l a afi:Lot ; afi:situeDans ?z ; afi:idBase ?id . ?z a afi:ZoneIndustrielle }",
    "SecteurActivite": "SELECT ?s WHERE { ?s a afi:SecteurActivite ; afi:relevDe ?o }",
    "Commodite": "SELECT ?z WHERE { ?z afi:aAcces ?a . ?a afi:commodite ?c ; afi:distanceKm ?d . ?c a afi:Commodite }",
    "Demarche": "SELECT ?d WHERE { ?d a afi:Demarche ; rdfs:label ?l }",
    "Incitation": "SELECT ?z WHERE { ?z afi:beneficieDe ?i . ?i a afi:Incitation ; afi:primeInvestissementPct ?p }",
    "Organisme": "SELECT ?o WHERE { ?o a afi:Organisme ; rdfs:label ?l }",
    "Projet": "SELECT ?l WHERE { afi:Projet rdfs:label ?l }",
    "ServiceAFI": "SELECT ?s WHERE { ?s a afi:ServiceAFI ; afi:offertPar ?o ; afi:connaissanceId ?k }",
}


def sparql(requete: str, g: Graph | None = None) -> list:
    return list((g or graphe()).query(PREFIXES + requete))


@dataclass
class Conseil:
    secteur: str
    organisme: str | None = None
    prioritaire: bool = False
    exclu_dr: bool = False
    commodites: list[str] = field(default_factory=list)
    explication: list[str] = field(default_factory=list)  # chaîne de raisonnement, en français (traduite à l'affichage)


def conseil_secteur(secteur: str) -> Conseil:
    """BF20 : « Un projet de pêche oriente vers l'APIA et des zones proches d'un port, avec l'explication du lien »."""
    s = uri(secteur)
    c = Conseil(secteur=secteur)
    q = f"""SELECT ?org ?prio ?exclu ?com WHERE {{
        OPTIONAL {{ <{s}> afi:relevDe ?o . BIND(STRAFTER(STR(?o), "Organisme_") AS ?org) }}
        OPTIONAL {{ <{s}> afi:secteurPrioritaire ?prio }}
        OPTIONAL {{ <{s}> afi:exclusDe ?ex . BIND(true AS ?exclu) }}
        OPTIONAL {{ <{s}> afi:necessiteProximite ?cm . BIND(STRAFTER(STR(?cm), "Commodite_") AS ?com) }}
    }}"""
    for org, prio, exclu, com in sparql(q):
        c.organisme = str(org) if org else c.organisme
        c.prioritaire = c.prioritaire or bool(prio and prio.toPython())
        c.exclu_dr = c.exclu_dr or bool(exclu)
        if com and str(com) not in c.commodites:
            c.commodites.append(str(com))
    return c


def zones_proches_sparql(commodite: str, limite: int = 5) -> list[tuple[int, float]]:
    """Zones triées par distance à une commodité, par le graphe (même résultat que le référentiel : test de cohérence)."""
    q = f"""SELECT ?id ?d WHERE {{ ?z afi:aAcces ?a ; afi:idBase ?id . ?a afi:commodite <{uri('Commodite/' + commodite)}> ;
            afi:distanceKm ?d }} ORDER BY ?d LIMIT {limite}"""
    return [(int(i), float(d)) for i, d in sparql(q)]


def labels(concept: str) -> dict[str, list[str]]:
    """Libellés d'un concept par balise de langue ; les libellés préférés (skos:prefLabel) en premier."""
    out: dict[str, list[str]] = {}
    q = f"""SELECT ?l WHERE {{ {{ <{uri(concept)}> <http://www.w3.org/2004/02/skos/core#prefLabel> ?l }}
            UNION {{ <{uri(concept)}> rdfs:label ?l }} }}"""
    for (lab,) in sparql(q):
        out.setdefault(lab.language or "", []).append(str(lab))
    return out


def verifier_coherence(g: Graph) -> list[str]:
    """Applique OWL RL (owlrl) sur une copie du graphe et renvoie les messages d'incohérence (liste vide = cohérent)."""
    copie = Graph()
    for t in g:
        copie.add(t)
    owlrl.DeductiveClosure(owlrl.OWLRL_Semantics, rdfs_closure=False, axiomatic_triples=False,
                           datatype_axioms=False).expand(copie)
    err = URIRef("http://www.daml.org/2002/03/agents/agent-ont#ErrorMessage")
    msg = URIRef("http://www.daml.org/2002/03/agents/agent-ont#error")
    from rdflib import RDF
    return [str(copie.value(n, msg)) for n in copie.subjects(RDF.type, err)]


__all__ = ["AFI", "Literal", "REQUETES_TEST", "conseil_secteur", "labels", "sparql", "verifier_coherence",
           "zones_proches_sparql"]
