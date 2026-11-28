# Tableau de mesures — agent Dalila

Jeu de test : `tests/jeu_de_test.yaml` — 121 questions, 11 scénarios, 8 langues (dont arabizi pour tn, dz, ly). Généré par `python scripts/evaluer.py`.

| Indicateur | Résultat | Cible |
|---|---|---|
| Langue et écriture détectées (BF1, BF3) | 100.0 % | — |
| Intention comprise (BF4, BF22) | 100.0 % | — |
| Exactitude des chiffres attendus (BNF1) | 100.0 % | 100 % |
| Zones / balises attendues (BF5) | 100.0 % | — |
| Cohérence entre langues (BNF13) | 100 % des scénarios | 100 % |
| Questions entièrement correctes | 100.0 % | — |
| Temps de réponse médian / max (BNF2) | 4.6 ms / 1401.5 ms | ≤ 35 s |

## Par langue

| Langue | Questions | Correctes |
|---|---|---|
| ar | 11 | 100 % |
| de | 11 | 100 % |
| dz | 11 | 100 % |
| dz-arabizi | 11 | 100 % |
| en | 11 | 100 % |
| fr | 11 | 100 % |
| ly | 11 | 100 % |
| ly-arabizi | 11 | 100 % |
| tn | 11 | 100 % |
| tn-arabizi | 11 | 100 % |
| tr | 11 | 100 % |

## Par scénario

| Scénario | Correctes | Cohérence entre langues |
|---|---|---|
| S01 — Recherche de terrain par lieu et superficie | 100 % | oui |
| S02 — Guidage vers un service sans en connaître le nom | 100 % | oui |
| S03 — Frais d'un service (exactitude des chiffres) | 100 % | oui |
| S04 — Recherche par proximité (port) | 100 % | oui |
| S05 — Description d'un projet (secteur pêche) — même résultat en arabe et en arabizi | 100 % | oui |
| S06 — Contact de l'AFI | 100 % | oui |
| S07 — Question hors données — aucune invention | 100 % | oui |
| S08 — Délais légaux après l'achat (obligations de l'acquéreur) | 100 % | oui |
| S09 — Incitations d'une région de développement régional (groupe 2) | 100 % | oui |
| S10 — Règle d'urbanisme d'une zone précise (cahier des charges de Korba) | 100 % | oui |
| S11 — Question reformulée — même connaissance (rôle de l'AFI ≈ « Missions de l'AFI ») | 100 % | oui |

Limites : ce jeu de test a été rédigé par l'équipe ; les phrases en dialecte doivent être relues par des locuteurs natifs, et la mesure de référence sera le jeu de questions du jury.
