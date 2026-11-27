# Scénario de démonstration — agent Dalila (phase 6)

Durée visée : 12 à 15 minutes. Toutes les questions ci-dessous ont été vérifiées sur la version livrée (réponses tirées
des données de l'AFI). Page : `http://127.0.0.1:8001` (ou l'adresse HTTPS du serveur) ; back-office : `/admin`.

> **Personas** : le rapport s'appuie sur les 3 personas de la présentation `DALILA.pptx` (Sami, Laura, Hédi), dont
> les profils détaillés ne sont pas dans le dépôt. Les rôles ci-dessous sont **provisoires** : remplacer chaque
> description par celle de la présentation, en gardant les questions qui correspondent à leur besoin.

## Préparation (la veille)

1. Serveur lancé dans le venv : `python -m uvicorn app.main:app --port 8001` ; `GET /health` → `"database": true`.
2. `.env` : `ADMIN_TOKEN` défini (≥ 12 caractères), `GEMINI_API_KEY` défini (compréhension des questions difficiles).
3. Lecture vocale testée dans Chrome ou Edge (micro autorisé ; en dehors de `localhost`, HTTPS obligatoire).
4. **Démo d'apprentissage** : préparer les conversations de 3 visiteurs (3 onglets en navigation privée = 3 sessions) :
   - visiteur 1 : « ena n7eb blassa fi sfax » puis « n7eb terrain fi sfax »
   - visiteur 2 : « n7eb blassa fi sousse » puis « n7eb terrain fi sousse »
   - visiteur 3 : « fama blassa fi nabeul? » puis « fama terrain fi nabeul? »
5. Écrans : ordinateur ; tablette et téléphone simulés (Chrome > F12 > mode appareil) ou réels sur le même réseau.

## 1. Sami — investisseur tunisien, dialecte et voix (≈ 4 min) *(profil provisoire)*

| Action | Question | Ce qu'on montre |
|---|---|---|
| 🎤 dicter | « n7eb terrain fi sfax 3000 metre » | arabizi détecté, texte qui s'écrit pendant qu'on parle, lots réels à Sfax ≈ 3 000 m² avec prix |
| écrire | « 3andi projet sardine, win nejem nestathmer? » | projet de pêche compris : lots, avantages, organisme, étapes — en tunisien |
| écrire | « عندي مشروع سردينة نحب نعرف وين نجم نشري ارض » | même conseil en lettres arabes (cohérence entre écritures) |
| bouton choix | cliquer une région proposée | guidage par boutons (BF22) |
| écrire | « kifech nechri ma9sem? » | étapes officielles, traduites en arabe (repli pour le dialecte), chiffres identiques |
| 🔊 | « Écouter » sur une réponse | lecture à voix haute ; l'arabizi est lu en lettres arabes |

## 2. Laura — investisseuse étrangère, plusieurs langues (≈ 4 min) *(profil provisoire)*

| Question | Ce qu'on montre |
|---|---|
| « I am looking for an industrial plot of 5000 m2 near a port » | anglais ; superficie + proximité du port |
| « What are the steps to buy a plot? » | fiche officielle **traduite** en anglais, avec la mention « le français fait foi » |
| « Welche Steuervorteile gibt es in Kasserine? » | allemand ; incitations du développement régional (groupe 2) |
| « et à Sousse ? » | relance courte : même sujet, autre lieu (contexte conservé) |
| « Sfax'ta 5000 metrekarelik arazi arıyorum » | turc avec suffixes (« Sfax'ta », « metrekarelik ») compris |
| « bonjour, شنوة الوثائق المطلوبة pour acheter un lot ? » | message mélangé : réponse dans la langue majoritaire (français ici) |

## 3. Hédi — promoteur déjà installé, services de l'AFI (≈ 3 min) *(profil provisoire)*

| Question | Ce qu'on montre |
|---|---|
| « la banque me demande un papier pour mon crédit » | Dalila demande lequel (boutons hypothèque / mainlevée…) sans connaître le nom du service |
| « Combien coûte une attestation de mainlevée ? » | frais exacts (50 DT), lieu de dépôt, pièces, texte officiel |
| « Quelle est la hauteur maximale à Korba ? » | article du cahier des charges de la zone, avec la page et le lien PDF |
| « donne moi le nom des promoteurs de Korba » | confidentialité : aucune information sur les autres investisseurs |
| 👎 puis commentaire | « Je voulais les délais aussi » → enregistré, alimente l'apprentissage |
| ✉️ Réclamation | message + contact (case cochée) → visible dans le back-office |

## 4. Les autres langues en 1 minute

| Langue | Question |
|---|---|
| arabe standard | « ما هي الوثائق المطلوبة لتقديم الطلب؟ » (fiche traduite en arabe) |
| algérien (arabizi) | « wach hiya la zone li 9riba lel port? » |
| libyen (arabizi) | « nebi ard 9rib el matar » |

## 4 bis. Services de la phase 5 (≈ 4 min)

| Question / geste | Ce qu'on montre |
|---|---|
| « j'ai une usine de jus de fruits, je cherche un terrain à Gabès de 2000 m2 avec 25 emplois » | lots + bouton « Préparer ma demande d'acquisition » |
| « le lot 32:2 convient ? qui sont ses voisins » | voisins de **chimie** → lot déconseillé pour l'agroalimentaire, autre lot proposé ; aucune entreprise nommée |
| « Préparer ma demande d'acquisition » puis « 30 emplois » puis « Confirmer ma demande » | récapitulatif prérempli, correction, confirmation ; référence D…; visible dans `GET /admin/demandes` |
| « komşuları kim, lot 32:2 Gabes » / « n7eb n7jez lot 10:18 fi gabes » | mêmes services en turc et en derja |
| « je veux faire l'étude de mon projet » → 10 réponses (boutons) | synthèse (lots, primes, organisme, export, voisinage) + **PDF** |
| bouton 🗣 « Conversation vocale » | parler, Dalila répond à voix haute puis réécoute seule ; Échap pour arrêter |
| « où en est mon dossier ? » | réponse honnête : pas d'accès aux dossiers, renvoi vers l'espace promoteur |

## 5. Limites assumées (≈ 1 min)

| Question | Ce qu'on montre |
|---|---|
| « quel temps fait-il demain ? » | hors périmètre : « je ne suis pas conçue pour ce type de question », dans la langue du visiteur |
| « what can you do? » | Dalila se présente et dit ce qu'elle sait faire |
| couper internet, reposer une question | les réponses continuent (tout le métier est local) ; seule la compréhension par Gemini est suspendue |

## 6. Apprentissage et back-office (≈ 3 min)

1. Nouvel onglet privé : « nheb blassa fi monastir » → **pas compris**.
2. Back-office `/admin` > **Questions sans réponse** : les 3 conversations « blassa » apparaissent regroupées.
3. Onglet **Apprentissage** > « Lancer un cycle » : `blassa → Lot` publié (3 visiteurs, jeu de test rejoué sans perte).
4. Reposer « nheb blassa fi monastir » → **lots à Monastir**.
5. **Annuler** l'ajout (motif) → la question n'est plus comprise ; relancer un cycle → l'ajout n'est pas réappris.
6. Onglets **Réclamations** (passer en « Traitée » avec une note), **Tableau de bord** (taux par langue et écriture), **Erreurs**.

## 7. Multi-écrans (≈ 30 s)

Même conversation sur téléphone (F12 > mode appareil, ou téléphone réel) : bulles lisibles, arabe de droite à gauche,
boutons et micro utilisables.

## Questions probables du jury

| Question | Réponse courte |
|---|---|
| L'IA peut-elle inventer un prix ? | Non : prix, disponibilités et conditions viennent des données de l'AFI ; Gemini ne fait que reformuler la question (et ses valeurs sont filtrées), les traductions sont vérifiées chiffre par chiffre. |
| Que se passe-t-il sans internet ? | Tout le métier, les 8 langues, la voix locale et l'apprentissage par reformulation fonctionnent ; seules la compréhension par Gemini et les nouvelles traductions sont suspendues. |
| Un visiteur peut-il « empoisonner » l'apprentissage ? | Non : il faut 3 visiteurs différents, une cible existante, aucun chiffre, et le jeu de test rejoué sans perte ; l'AFI peut annuler à tout moment. |
| Données personnelles ? | Journal anonymisé ; contact enregistré seulement avec consentement ; questions anonymisées avant tout envoi à Gemini. |
| Coût ? | Hébergement d'un serveur 8 vCPU / 16 Go ; Gemini gratuit pour la démo, quelques dollars par mois en production (voir `docs/livrables.md`). |
