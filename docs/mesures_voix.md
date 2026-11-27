# Mesures de la voix — agent Dalila

Jeu : `tests/voix/jeu_voix.yaml` — 5 enregistrement(s). Généré par `python scripts/evaluer_voix.py`.

| Indicateur | Résultat | Cible |
|---|---|---|
| Taux d'erreurs de mots (WER) moyen | 2.9 % | — |
| Taux d'erreurs de caractères (CER) moyen | 0.3 % | — |
| Durée de reconnaissance médiane / max | 2.0 s / 3.8 s | ≤ 4 s (BNF3) |
| Question dictée → bonne zone ou bonne réponse (BF7) | 100 % | — |

| Fichier | Langue | Moteur | Audio | Reconnaissance | WER | CER | Texte reconnu | Intention | Réponse juste |
|---|---|---|---|---|---|---|---|---|---|
| fr_terrain_sfax.wav | fr | whisper_multilingue | 5.0 s | 3.8 s | 0 % | 0 % | Je cherche un terrain industriel de 3000 mètres carrés à Sfax | recherche_terrain | oui |
| fr_situation_fonciere.wav | fr | whisper_multilingue | 4.2 s | 2.0 s | 0 % | 0 % | Combien coûte une attestation de situation foncière ? | service_afi | oui |
| fr_terrain_sfax_faible.webm | fr | whisper_multilingue | 5.0 s | 2.0 s | 0 % | 0 % | Je cherche un terrain industriel de 3000 mètres carrés à Sfax | recherche_terrain | oui |
| en_plot_port.wav | en | whisper_multilingue | 5.0 s | 2.0 s | 14 % | 1 % | I am looking for an industrial plot of 5,000 square meters near a port. | recherche_terrain | oui |
| en_incentives.wav | en | whisper_multilingue | 3.1 s | 1.9 s | 0 % | 0 % | which region gives me the best incentives. | incitations | oui |

Limite : tant que le jeu ne contient que des voix de synthèse, ces chiffres vérifient la chaîne complète mais pas la reconnaissance du dialecte réel ; ajouter des enregistrements de locuteurs tunisiens, algériens et libyens dans `tests/voix/`.
