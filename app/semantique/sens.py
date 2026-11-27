"""Recherche par le sens (BF17) : plongements multilingues (paraphrase-multilingual-MiniLM-L12-v2, ONNX, local).

Une question reformulée, ou posée dans une autre langue, retrouve le même texte officiel :
« la banque me demande un document pour un crédit » ≈ « attestation d'insertion d'hypothèque (prêt bancaire) ».
- Le modèle tourne en local (aucune donnée envoyée à l'extérieur, BNF9) ; il est facultatif : s'il manque,
  l'agent continue avec BM25 et l'ontologie (BNF4).
- Les vecteurs des textes sont calculés une fois et gardés sur disque (data/vecteurs_*.npz).
"""
import hashlib
import logging
import threading
from functools import lru_cache
from pathlib import Path

import numpy as np

from app.config import get_settings
from app.metier.recherche_texte import Doc

log = logging.getLogger("dalila.sens")
_verrou = threading.Lock()


@lru_cache
def modele():
    s = get_settings()
    if not s.embeddings_actifs:
        return None
    try:
        from fastembed import TextEmbedding
        return TextEmbedding(s.embeddings_modele, cache_dir=s.embeddings_cache)
    except Exception as exc:  # modèle absent ou bibliothèque indisponible : on continue sans
        log.warning("Recherche par le sens désactivée : %s", exc)
        return None


def vecteurs(textes: list[str]) -> np.ndarray | None:
    m = modele()
    if m is None:
        return None
    with _verrou:  # le moteur ONNX n'est pas prévu pour des appels concurrents
        v = np.array(list(m.embed(textes)), dtype=np.float32)
    return v / np.linalg.norm(v, axis=1, keepdims=True)


def _textes(d: Doc) -> list[str]:
    """Deux vues par document : le titre seul (question officielle) et le titre avec le début du texte.
    Le meilleur des deux scores est retenu : une paraphrase courte rejoint mieux un titre qu'un long texte."""
    return [d.titre, f"{d.titre}\n{d.texte[:600]}"]


class IndexSens:
    def __init__(self, nom: str, docs: list[Doc]):
        self.nom, self.docs = nom, docs
        self.matrice = self._charger_ou_calculer()

    def _charger_ou_calculer(self) -> np.ndarray | None:
        if modele() is None or not self.docs:
            return None
        textes = [t for d in self.docs for t in _textes(d)]
        empreinte = hashlib.sha1("\x00".join(textes).encode()).hexdigest()[:16]
        fichier = Path(f"data/vecteurs_{self.nom}_{empreinte}.npz")
        if fichier.exists():
            with np.load(fichier) as z:  # « with » : sous Windows, un fichier resté ouvert ne peut plus être remplacé
                return z["v"]
        # Calcul incrémental : on réutilise les vecteurs des textes inchangés (l'apprentissage modifie peu de textes).
        h = [hashlib.sha1(t.encode()).hexdigest() for t in textes]
        connus: dict[str, np.ndarray] = {}
        for ancien in Path("data").glob(f"vecteurs_{self.nom}_*.npz"):
            try:
                with np.load(ancien) as z:
                    if "h" in z:
                        connus.update(zip(z["h"].tolist(), z["v"]))
            except (OSError, ValueError):
                pass
        manquants = [i for i, x in enumerate(h) if x not in connus]
        if manquants:
            nouveaux = vecteurs([textes[i] for i in manquants])
            if nouveaux is None:
                return None
            connus.update({h[i]: nouveaux[j] for j, i in enumerate(manquants)})
        v = np.stack([connus[x] for x in h]).astype(np.float32)
        for ancien in Path("data").glob(f"vecteurs_{self.nom}_*.npz"):
            ancien.unlink(missing_ok=True)
        np.savez_compressed(fichier, v=v, h=np.array(h))
        return v

    def chercher(self, question: str, k: int = 3, filtre=None) -> list[tuple[float, Doc]]:
        if self.matrice is None:
            return []
        q = vecteurs([question])
        if q is None:
            return []
        scores = (self.matrice @ q[0]).reshape(len(self.docs), -1).max(axis=1)
        ordre = np.argsort(-scores)
        res = []
        for i in ordre:
            d = self.docs[int(i)]
            if filtre and not filtre(d):
                continue
            res.append((float(scores[i]), d))
            if len(res) == k:
                break
        return res


_index: dict[str, IndexSens] = {}


def index(nom: str, docs_fn) -> IndexSens:
    """Index par corpus (« connaissances », « sources », « cahiers »), recalculé si les textes changent."""
    docs = docs_fn()
    ix = _index.get(nom)
    if ix is None or ix.docs is not docs:
        ix = _index[nom] = IndexSens(nom, docs)
    return ix


def oublier(nom: str) -> None:
    _index.pop(nom, None)
