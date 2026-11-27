"""Audit de sécurité avant livraison (phase 6) : dépendances vulnérables et secrets dans le dépôt.

    python scripts/audit_securite.py

1. pip-audit sur requirements.txt (base de vulnérabilités PyPI/OSV) — installer avec : pip install pip-audit
2. Recherche de secrets dans les fichiers suivis par Git (clés d'API, jetons, mots de passe, fichiers .env, dumps).
Code de sortie 1 si un problème est trouvé.
"""
import re
import shutil
import subprocess
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
MOTIFS = {
    "clé Google / Gemini": re.compile(r"AIza[0-9A-Za-z_\-]{30,}"),
    "clé Azure Speech": re.compile(r"(?i)azure_speech_key\s*=\s*['\"]?[0-9a-f]{32}"),
    "jeton générique": re.compile(r"(?i)(api[_-]?key|secret|token|password|mot_de_passe)\s*[=:]\s*['\"][^'\"\s]{16,}['\"]"),
    "clé privée": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
}
INTERDITS = re.compile(r"(^|/)(\.env|.*\.sql|.*\.db|.*\.pem|.*\.key)$")


def fichiers_suivis() -> list[Path]:
    try:
        sortie = subprocess.run(["git", "ls-files"], cwd=RACINE, capture_output=True, text=True, check=True).stdout
        return [RACINE / f for f in sortie.splitlines()]
    except (OSError, subprocess.CalledProcessError):  # pas un dépôt Git : on parcourt le dossier (hors data/, .venv/)
        return [p for p in RACINE.rglob("*") if p.is_file() and not {"data", ".venv", ".git"} & set(p.parts)]


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    problemes = 0
    print("== Dépendances (pip-audit)")
    if shutil.which("pip-audit"):
        r = subprocess.run(["pip-audit", "-r", str(RACINE / "requirements.txt"), "--progress-spinner", "off"])
        problemes += r.returncode != 0
    else:
        print("pip-audit absent : pip install pip-audit")
        problemes += 1
    print("\n== Secrets et fichiers sensibles dans le dépôt")
    for p in fichiers_suivis():
        rel = p.relative_to(RACINE).as_posix()
        if INTERDITS.search(rel) and not rel.endswith(".env.example"):
            print(f"FICHIER SENSIBLE VERSIONNÉ : {rel}")
            problemes += 1
            continue
        if p.suffix in {".png", ".wav", ".webm", ".onnx", ".bin", ".npz", ".zip", ".pdf"}:
            continue
        try:
            texte = p.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for nom, motif in MOTIFS.items():
            for m in motif.finditer(texte):
                ligne = texte.count("\n", 0, m.start()) + 1
                print(f"{nom} possible : {rel}:{ligne}")
                problemes += 1
    print("\nAucun problème trouvé." if not problemes else f"\n{problemes} problème(s) à corriger.")
    return 1 if problemes else 0


if __name__ == "__main__":
    sys.exit(main())
