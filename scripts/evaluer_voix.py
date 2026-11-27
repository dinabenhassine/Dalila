"""Mesures de la voix (livrable « tableau de mesures » : erreurs de reconnaissance vocale, temps de réponse).

Usage : python scripts/evaluer_voix.py [--jeu tests/voix/jeu_voix.yaml] [--sortie docs/mesures_voix.md]

Pour chaque enregistrement : taux d'erreurs de mots (WER) et de caractères (CER) face à la référence,
durée de la reconnaissance (cible BNF3 : ≤ 4 s), puis la question reconnue est posée à l'agent :
la bonne zone ou la bonne intention est-elle obtenue (recette BF7) ?
"""
import argparse
import re
import statistics
import sys
import unicodedata
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.pipeline import traiter  # noqa: E402
from app.redaction.garde_fous import nombres  # noqa: E402
from app.schemas import ChatRequest  # noqa: E402
from app.voix import stt  # noqa: E402


def _norm(t: str) -> list[str]:
    t = unicodedata.normalize("NFKC", t.lower())
    t = re.sub(r"[^\w\s]", " ", t)
    return t.split()


def distance(a: list, b: list) -> int:
    d = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        prec, d[0] = d[0], i
        for j, y in enumerate(b, 1):
            prec, d[j] = d[j], min(d[j] + 1, d[j - 1] + 1, prec + (x != y))
    return d[len(b)]


def wer(ref: str, hyp: str) -> float:
    r = _norm(ref)
    return distance(r, _norm(hyp)) / max(len(r), 1)


def cer(ref: str, hyp: str) -> float:
    r = list(" ".join(_norm(ref)))
    return distance(r, list(" ".join(_norm(hyp)))) / max(len(r), 1)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--jeu", default="tests/voix/jeu_voix.yaml")
    ap.add_argument("--sortie", default="docs/mesures_voix.md")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    dossier = Path(args.jeu).parent
    jeu = yaml.safe_load(Path(args.jeu).read_text(encoding="utf-8"))
    lignes, res = [], []
    for e in jeu["enregistrements"]:
        t = stt.transcrire((dossier / e["fichier"]).read_bytes(), e.get("lang"))
        r = traiter(ChatRequest(message=t.texte, lang=e.get("lang")))
        att = e.get("attendu", {})
        zones = {int(z) for z in re.findall(r"\[\[ZONE:(\d+):", r.message)}
        ok = (not att.get("intention") or r.intention == att["intention"]) and \
             (not att.get("zones_possibles") or (zones and zones <= set(att["zones_possibles"]))) and \
             all(c in nombres(r.message) for c in att.get("chiffres", []))
        res.append({"wer": wer(e["reference"], t.texte), "cer": cer(e["reference"], t.texte), "ms": t.duree_ms, "ok": ok})
        lignes.append(f"| {e['fichier']} | {e.get('lang')} | {t.moteur} | {t.duree_audio_s:.1f} s | {t.duree_ms / 1000:.1f} s | "
                      f"{100 * res[-1]['wer']:.0f} % | {100 * res[-1]['cer']:.0f} % | {t.texte} | {r.intention} | "
                      f"{'oui' if ok else 'non'} |")
    sortie = ["# Mesures de la voix — agent Dalila", "",
              f"Jeu : `{args.jeu}` — {len(res)} enregistrement(s). Généré par `python scripts/evaluer_voix.py`.", "",
              "| Indicateur | Résultat | Cible |", "|---|---|---|",
              f"| Taux d'erreurs de mots (WER) moyen | {100 * statistics.mean(x['wer'] for x in res):.1f} % | — |",
              f"| Taux d'erreurs de caractères (CER) moyen | {100 * statistics.mean(x['cer'] for x in res):.1f} % | — |",
              f"| Durée de reconnaissance médiane / max | {statistics.median(x['ms'] for x in res) / 1000:.1f} s / "
              f"{max(x['ms'] for x in res) / 1000:.1f} s | ≤ 4 s (BNF3) |",
              f"| Question dictée → bonne zone ou bonne réponse (BF7) | {100 * sum(x['ok'] for x in res) / len(res):.0f} % | — |",
              "", "| Fichier | Langue | Moteur | Audio | Reconnaissance | WER | CER | Texte reconnu | Intention | Réponse juste |",
              "|---|---|---|---|---|---|---|---|---|---|", *lignes, "",
              "Limite : tant que le jeu ne contient que des voix de synthèse, ces chiffres vérifient la chaîne complète "
              "mais pas la reconnaissance du dialecte réel ; ajouter des enregistrements de locuteurs tunisiens, "
              "algériens et libyens dans `tests/voix/`."]
    Path(args.sortie).write_text("\n".join(sortie) + "\n", encoding="utf-8")
    print("\n".join(sortie))


if __name__ == "__main__":
    main()
