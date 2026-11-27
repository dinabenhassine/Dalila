"""Évaluation automatique de l'agent sur tests/jeu_de_test.yaml (livrable « tableau de mesures »).

Usage : python scripts/evaluer.py [--sortie docs/mesures.md]

Mesures, par question puis agrégées par scénario et par langue :
- langue et écriture détectées (BF1, BF3) ;
- intention comprise (BF4, BF22) ;
- exactitude : chaque chiffre attendu figure dans la réponse ; les zones citées sont celles attendues (BNF1) ;
- cohérence : la même question donne les mêmes zones et lots dans toutes les langues (BNF13) ;
- temps de réponse (BNF2).
Les phrases marquées `ambigu` sont posées avec la langue de l'interface, comme dans l'usage réel.
"""
import argparse
import re
import statistics
import sys
import time
from collections import defaultdict
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.agent import action_choix  # noqa: E402
from app.pipeline import prechauffer, traiter  # noqa: E402
from app.redaction.garde_fous import _canon, nombres  # noqa: E402
from app.schemas import ChatRequest  # noqa: E402

_TAG = re.compile(r"\[\[(ZONE|LOT):(\d+):")
_CHOIX = re.compile(r"\[\[CHOIX:([^\]]+)\]\]")


def _contient_fiche(message: str, extrait_fr: str) -> bool:
    """La fiche attendue est dans la réponse : en français, ou dans sa traduction validée (même fiche, autre langue)."""
    if extrait_fr in message:
        return True
    from app.llm import _traductions_validees
    from app.metier.recherche_texte import index_connaissances
    from app.agent import _sans_source
    import hashlib
    for d in index_connaissances().docs:
        corps, _ = _sans_source(d.texte)
        if extrait_fr in corps:
            fiche = _traductions_validees().get(hashlib.sha1(corps.encode()).hexdigest(), {})
            if any(isinstance(t, str) and t.split("\n")[0] in message for k, t in fiche.items() if k != "connaissance_id"):
                return True
    return False


def _chiffre_present(attendu: str, message: str) -> bool:
    plat = message.replace(" ", " ")
    return attendu in plat or _canon(attendu) in nombres(message)


def evaluer_question(sc: dict, q: dict) -> dict:
    att = sc["attendu"]
    t0 = time.perf_counter()
    r = traiter(ChatRequest(message=q["texte"], lang=q["lang"] if q.get("ambigu") else None))
    message, intention = r.message, r.intention
    res = {"scenario": sc["id"], "lang": q["lang"], "script": q["script"], "texte": q["texte"],
           "lang_ok": r.lang == q["lang"] and r.script == q["script"], "intention": intention, "source": r.source}

    # Question à choix (BF22) : on simule le clic sur le bouton du service attendu, puis on contrôle la fiche.
    if att.get("question_a_choix"):
        res["choix_ok"] = intention == "choix_service"
        bouton = next((c for c in _CHOIX.findall(message)
                       if (action_choix(c) or ("", {}))[1].get("services") == [att["service"]]), None)
        res["choix_ok"] = res["choix_ok"] and bouton is not None
        if bouton:
            r2 = traiter(ChatRequest(message=bouton, history=[{"role": "user", "content": q["texte"]},
                                                              {"role": "assistant", "content": message}]))
            message, intention = r2.message, r2.intention
            res["lang_ok"] = res["lang_ok"] and r2.lang == q["lang"]
    attendues = att["intention"] if isinstance(att["intention"], list) else [att["intention"]]
    attendues = ["connaissance"] if attendues == ["hors_perimetre"] else attendues
    res["intention_ok"] = intention in attendues or (att["intention"] == "hors_perimetre" and r.source == "secours")
    if att.get("question_a_choix"):
        res["intention_ok"] = res["choix_ok"] and intention == "service_afi"
    res["chiffres_ok"] = all(_chiffre_present(c, message) for c in att.get("chiffres", []))
    if att.get("contact_afi"):
        res["chiffres_ok"] = res["chiffres_ok"] and "+216 71 124 260" in message
    if att.get("source"):
        res["intention_ok"] = res["intention_ok"] and r.source == att["source"]
    tags = _TAG.findall(message)
    res["zones"] = sorted({int(i) for k, i in tags if k == "ZONE"})
    res["lots"] = sorted({int(i) for k, i in tags if k == "LOT"})
    if att.get("zones_possibles"):
        res["zones_ok"] = bool(res["zones"]) and set(res["zones"]) <= set(att["zones_possibles"])
    else:
        res["zones_ok"] = all(b in message for b in att.get("balises", []))
    if att.get("organismes"):
        res["zones_ok"] = res["zones_ok"] and all(o in message for o in att["organismes"])
    if att.get("ref"):
        res["chiffres_ok"] = res["chiffres_ok"] and r.ref == att["ref"]
    if att.get("source_contient"):
        res["chiffres_ok"] = res["chiffres_ok"] and _contient_fiche(message, att["source_contient"])
    res["ms"] = (time.perf_counter() - t0) * 1000
    res["ok"] = all(res[k] for k in ("lang_ok", "intention_ok", "chiffres_ok", "zones_ok"))
    return res


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sortie", default="docs/mesures.md")
    ap.add_argument("--jeu", default="tests/jeu_de_test.yaml")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    jeu = yaml.safe_load(Path(args.jeu).read_text(encoding="utf-8"))
    prechauffer()  # chargement des index, comme au démarrage du service
    from app import llm
    llm._traduire_en_fond = lambda *a: None  # l'évaluation lit les traductions en cache, sans en demander de nouvelles

    resultats = [evaluer_question(sc, q) for sc in jeu["scenarios"] for q in sc["questions"]]

    # Cohérence entre langues (BNF13) : mêmes zones et mêmes lots pour un même scénario.
    coherence = {}
    for sc in jeu["scenarios"]:
        ens = {(tuple(r["zones"]), tuple(r["lots"])) for r in resultats if r["scenario"] == sc["id"]}
        coherence[sc["id"]] = len(ens) == 1

    def taux(rs, cle):
        return 100 * sum(r[cle] for r in rs) / len(rs)

    lignes = ["# Tableau de mesures — agent Dalila", "",
              f"Jeu de test : `{args.jeu}` — {len(resultats)} questions, {len(jeu['scenarios'])} scénarios, 8 langues "
              "(dont arabizi pour tn, dz, ly). Généré par `python scripts/evaluer.py`.", "",
              "| Indicateur | Résultat | Cible |", "|---|---|---|",
              f"| Langue et écriture détectées (BF1, BF3) | {taux(resultats, 'lang_ok'):.1f} % | — |",
              f"| Intention comprise (BF4, BF22) | {taux(resultats, 'intention_ok'):.1f} % | — |",
              f"| Exactitude des chiffres attendus (BNF1) | {taux(resultats, 'chiffres_ok'):.1f} % | 100 % |",
              f"| Zones / balises attendues (BF5) | {taux(resultats, 'zones_ok'):.1f} % | — |",
              f"| Cohérence entre langues (BNF13) | {100 * sum(coherence.values()) / len(coherence):.0f} % des scénarios | 100 % |",
              f"| Questions entièrement correctes | {taux(resultats, 'ok'):.1f} % | — |",
              f"| Temps de réponse médian / max (BNF2) | {statistics.median(r['ms'] for r in resultats):.1f} ms / "
              f"{max(r['ms'] for r in resultats):.1f} ms | ≤ 35 s |", "",
              "## Par langue", "", "| Langue | Questions | Correctes |", "|---|---|---|"]
    par_lang = defaultdict(list)
    for r in resultats:
        par_lang[r["lang"] + ("-arabizi" if r["script"] == "arabizi" else "")].append(r)
    for k in sorted(par_lang):
        lignes.append(f"| {k} | {len(par_lang[k])} | {taux(par_lang[k], 'ok'):.0f} % |")
    lignes += ["", "## Par scénario", "", "| Scénario | Correctes | Cohérence entre langues |", "|---|---|---|"]
    for sc in jeu["scenarios"]:
        rs = [r for r in resultats if r["scenario"] == sc["id"]]
        lignes.append(f"| {sc['id']} — {sc['titre']} | {taux(rs, 'ok'):.0f} % | {'oui' if coherence[sc['id']] else 'non'} |")
    echecs = [r for r in resultats if not r["ok"]]
    if echecs:
        lignes += ["", "## Échecs", "", "| Scénario | Langue | Question | Langue ok | Intention | Chiffres | Zones |",
                   "|---|---|---|---|---|---|---|"]
        for r in echecs:
            lignes.append(f"| {r['scenario']} | {r['lang']}/{r['script']} | {r['texte']} | {r['lang_ok']} | "
                          f"{r['intention']} ({r['intention_ok']}) | {r['chiffres_ok']} | {r['zones_ok']} |")
    lignes += ["", "Limites : ce jeu de test a été rédigé par l'équipe ; les phrases en dialecte doivent être relues par des "
               "locuteurs natifs, et la mesure de référence sera le jeu de questions du jury."]
    Path(args.sortie).write_text("\n".join(lignes) + "\n", encoding="utf-8")
    print("\n".join(lignes))


if __name__ == "__main__":
    main()
