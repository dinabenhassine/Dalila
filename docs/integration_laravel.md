# Intégration dans l'application Laravel de la carte (phase 6)

Dalila est un service Python appelé **par le serveur Laravel** (pas par le navigateur) : la route existante
`POST /carte/chatbot` transmet la question à `POST /chat`, avec un délai de 35 s, et garde sa réponse de secours
si le service ne répond pas (BNF4, BNF11). Le navigateur ne voit jamais l'adresse du service ni le jeton d'administration.

```
Navigateur ── POST /carte/chatbot ──► Laravel (ChatbotController) ── POST /chat ──► Dalila (127.0.0.1:8001)
                                         │ échec / délai > 35 s
                                         └──► reponseDeSecours() existante
```

## 1. Configuration Laravel (`.env` et `config/services.php`)

```dotenv
DALILA_URL=http://127.0.0.1:8001
DALILA_TIMEOUT=35
DALILA_ADMIN_TOKEN=          # même valeur que ADMIN_TOKEN de Dalila (back-office uniquement)
```

```php
// config/services.php
'dalila' => [
    'url'         => env('DALILA_URL', 'http://127.0.0.1:8001'),
    'timeout'     => (int) env('DALILA_TIMEOUT', 35),
    'admin_token' => env('DALILA_ADMIN_TOKEN'),
],
```

## 2. `ChatbotController` — question du visiteur

```php
<?php
namespace App\Http\Controllers;

use Illuminate\Http\Request;
use Illuminate\Support\Facades\Http;
use Illuminate\Support\Facades\Log;

class ChatbotController extends Controller
{
    private const LANGUES = ['tn', 'fr', 'en', 'ar', 'dz', 'ly', 'de', 'tr'];

    public function chat(Request $request)
    {
        $data = $request->validate([
            'message'   => 'required|string|max:2000',
            'history'   => 'array|max:60',
            'history.*.role'    => 'in:user,assistant',
            'history.*.content' => 'string|max:4000',
            'lang'      => 'nullable|in:' . implode(',', self::LANGUES),   // indice seulement : la langue est détectée
            'voix'      => 'boolean',
        ]);

        $corps = [
            'message'    => $data['message'],
            'history'    => $data['history'] ?? [],
            'lang'       => $data['lang'] ?? null,
            'voix'       => (bool) ($data['voix'] ?? false),
            'session_id' => substr(hash('sha256', $request->session()->getId()), 0, 32),   // jamais l'id brut
            'contexte'   => [
                'page'         => $request->input('page'),
                'zone_id'      => $request->integer('zone_id') ?: null,
                'lot_id'       => $request->integer('lot_id') ?: null,
                'favoris'      => $request->input('favoris', []),
                'promoteur_id' => auth('promoteur')->id(),   // null si non connecté
            ],
        ];

        try {
            $r = Http::timeout(config('services.dalila.timeout'))
                ->acceptJson()
                ->post(rtrim(config('services.dalila.url'), '/') . '/chat', $corps);
            if ($r->successful()) {
                return response()->json($r->json());   // {message, lang, script, source, action, log_id, lecture…}
            }
            Log::warning('Dalila HTTP ' . $r->status());
        } catch (\Throwable $e) {
            Log::warning('Dalila indisponible : ' . $e->getMessage());
        }
        return response()->json($this->reponseDeSecours($data['lang'] ?? 'fr'));   // méthode existante
    }

    /** 👍 / 👎 (alimente l'apprentissage) */
    public function avis(Request $request)
    {
        $data = $request->validate(['log_id' => 'required|integer', 'utile' => 'required|boolean',
                                    'commentaire' => 'nullable|string|max:500']);
        return $this->relayer('/avis', $data);
    }

    /** Réclamation à l'AFI, ou signalement « mauvaise réponse » */
    public function reclamation(Request $request)
    {
        $data = $request->validate([
            'type'    => 'required|in:reclamation,mauvaise_reponse',
            'message' => 'required|string|max:2000',
            'log_id'  => 'nullable|integer',
            'contact' => 'nullable|string|max:200',
            'consentement_contact' => 'boolean',
        ]);
        $data['session_id'] = substr(hash('sha256', $request->session()->getId()), 0, 32);
        return $this->relayer('/reclamation', $data);
    }

    private function relayer(string $chemin, array $data)
    {
        try {
            $r = Http::timeout(10)->acceptJson()->post(rtrim(config('services.dalila.url'), '/') . $chemin, $data);
            return response()->json($r->json(), $r->status());
        } catch (\Throwable $e) {
            return response()->json(['enregistre' => false], 503);
        }
    }
}
```

Routes (`routes/web.php`, protégées par le middleware CSRF habituel et une limite de débit Laravel) :

```php
Route::middleware('throttle:30,1')->group(function () {
    Route::post('/carte/chatbot', [ChatbotController::class, 'chat']);
    Route::post('/carte/chatbot/avis', [ChatbotController::class, 'avis']);
    Route::post('/carte/chatbot/reclamation', [ChatbotController::class, 'reclamation']);
});
```

> Derrière Laravel, toutes les requêtes arrivent à Dalila depuis la même adresse (le serveur). La limite de débit
> par visiteur se fait donc dans Laravel (`throttle`) ; dans Dalila, relever `DEBIT_CHAT_PAR_MINUTE` (ex. 600).

## 3. Affichage dans la fenêtre de la carte

**Langues** : ajouter les codes `tn`, `dz`, `ly`, `de`, `tr` à la liste de l'interface. La langue réelle est détectée
par Dalila à chaque message (`lang` et `script` de la réponse) ; le sélecteur n'est qu'un indice.

**Droite à gauche** : afficher chaque bulle avec `dir="auto"` (ou `dir="rtl"` si `script === "arabe"`).

**Balises de la réponse** (remplacer avant affichage, après échappement HTML) :

| Balise | Affichage |
|---|---|
| `[[ZONE:931006:Sidi Bouzid]]` | lien qui centre la carte sur la zone 931006 |
| `[[LOT:5112:Lot 15]]` | lien qui ouvre la fiche du lot 5112 |
| `[[CHOIX:Sfax]]` | bouton ; au clic, envoyer le texte « Sfax » comme nouvelle question |
| `[[PDF:https://…pdf:Cahier des charges]]` | lien vers le PDF (nouvel onglet) |
| `[[PDF:/etude/E261127-E0FE74.pdf:Télécharger l'étude]]` | lien vers le PDF de l'étude de projet (servi par Dalila) |
| `**texte**` | gras |

Le champ `action` peut déclencher une action de la carte :

| `action` | À faire côté Laravel |
|---|---|
| `ouvrir_zone:931006` / `ouvrir_lot:5112` | centrer la carte sur la zone / ouvrir la fiche du lot |
| `demande_brouillon:D261127-87AC` | rien (récapitulatif affiché, en attente de confirmation du visiteur) |
| `ouvrir_demande:D261127-87AC` | ouvrir le **formulaire officiel** de demande d'acquisition prérempli avec la demande `GET /admin/demandes` correspondante (lot, zone, superficie, activité, emplois, investissement) ; le promoteur complète identité et pièces et valide lui-même ; passer ensuite la demande en `transmise` (`POST /admin/demandes/{ref}` `{"statut": "transmise"}`) |
| `etude:E…` / `etude_terminee:E…` | étude de projet en cours / terminée ; le PDF est servi par Dalila à `/etude/<ref>.pdf` (relayer cette route) |

**Promoteur connecté** : envoyer `contexte.promoteur_id` et `contexte.favoris` (identifiants des lots favoris ; « mes favoris » les liste avec leur disponibilité), jamais de données de dossier. Dalila ne lit pas les dossiers :
à « où en est mon dossier ? », elle renvoie vers « Mes dossiers » de l'espace promoteur. **Lot sélectionné** : envoyer
`contexte.lot_id` ; « qui sont les voisins ? » et « préparer ma demande » s'appliquent alors à ce lot.
Le JavaScript de `app/static/index.html` (fonction `rendre`) fait exactement ces remplacements : à reprendre tel quel.

**Avis et réclamations** : sous chaque réponse, 👍 / 👎 / « Réclamation » avec le `log_id` de la réponse
(voir `barreAvis` et `ouvrirFormulaire` dans `app/static/index.html`), envoyés aux routes Laravel ci-dessus.

**Micro** : la page doit être servie en **HTTPS** (le navigateur refuse le micro en HTTP, sauf sur `localhost`).

## 4. Back-office AdminLTE

Le back-office Laravel lit l'API d'administration **côté serveur**, avec `DALILA_ADMIN_TOKEN` dans l'en-tête
`X-Admin-Token` (jamais exposé au navigateur) :

| Écran AdminLTE | Appel |
|---|---|
| Tableau de bord | `GET /admin/tableau?jours=30` |
| Questions sans réponse (BF12) | `GET /admin/questions-sans-reponse` |
| Réclamations | `GET /admin/reclamations?statut=nouvelle` ; `POST /admin/reclamations/{id}` `{statut, note}` |
| Apprentissage (BF18, BF21) | `GET /admin/apprentissage` ; `POST /admin/apprentissage/lancer` ; `POST /admin/apprentissage/{id}/annuler` `{motif}` ; `POST /admin/apprentissage/retour/{version}` |
| Sources URL (BF14, BF15) | `GET/POST /admin/sources` ; `POST /admin/sources/{id}/relire` ; `DELETE /admin/sources/{id}` |
| Erreurs internes | `GET /admin/erreurs` |

```php
$admin = Http::withHeaders(['X-Admin-Token' => config('services.dalila.admin_token')])
    ->baseUrl(config('services.dalila.url'))->timeout(15);
$reclamations = $admin->get('/admin/reclamations', ['statut' => 'nouvelle'])->json();
```

En attendant l'intégration, la page autonome `https://<serveur>/admin` offre les mêmes écrans.

## 5. API d'administration ajoutée (cahier §V, cas 13, 15, 16)

| Route | Rôle | Usage |
|---|---|---|
| `GET /admin/besoins?jours=30` | agent | conversations analysées : profil, intention, stade, sentiment, projet, questions sans réponse |
| `GET /admin/demandes`, `POST /admin/demandes/{ref}` | agent | demandes préremplies ; passer en `transmise` ou `annulee` |
| `GET /admin/concepts`, `POST /admin/synonymes` | agent | ajouter un synonyme contrôlé et versionné |
| `POST /admin/connaissances/recharger` | agent | après un changement dans `chatbot_connaissances` |
| `GET/POST /admin/parametres` | admin | langues actives, moteurs de voix, Gemini, apprentissage automatique |
| `GET /admin/qui` | — | rôle du jeton (`admin` ou `agent`) |

Rôles : `ADMIN_TOKEN` donne tout ; `AGENT_TOKEN` (facultatif) donne tout sauf les paramètres.
