# Clear Soken

Une appli web installable (PWA) pour les patients hospitalisés en psychiatrie. Elle les aide à prendre soin d'eux pendant le séjour, puis à reprendre contact avec la vie sociale après la sortie.

Le patient scanne un QR code affiché dans le service : l'appli s'ouvre et s'installe sur l'écran d'accueil. Pas de store, pas de compte.

## Fonctionnalités (V1)

| Écran | Rôle |
|---|---|
| **Accueil** | Résumé du jour, invitation à installer l'appli |
| **Humeur** | Météo intérieure en un geste + note libre, frise de la semaine |
| **Respirer** | Cohérence cardiaque guidée (2 ou 5 min), exercice d'ancrage 5-4-3-2-1 |
| **Ma voix** | Mémos vocaux en un geste : enregistrer, réécouter, renommer, partager. Raccourci « Enregistrer » sur l'icône de l'appli (appui long) |
| **Mes séances** | Préparer la prochaine séance (sujets cochés au fil de la semaine), carnet des séances : notes, « à essayer », ressenti, thèmes, recherche. Import des notes Google Keep (via clearmind-tools `keep.py`). Sauvegarde **chiffrée** par mot de passe |
| **Échelons** | Petits pas en 4 paliers (soin de soi → autres → lien → sortie), personnalisables |
| **Ressources** | Annuaire : écoute, GEM, Clubhouse, CMP, proches… |
| **Trouver un centre** | Addictions (alcool, cannabis, cocaïne, opioïdes, tabac, jeux…) et besoin (suivi, sevrage à l'hôpital, séjour/post-cure, groupe ou association, réduction des risques) : le lieu le plus adapté autour de moi (GPS) ou de mon futur chez-moi (adresse, ville, ou un lieu de « Ma sortie »). Appeler, itinéraire, associations d'entraide (AA, NA, Vie Libre…), lignes d'écoute |
| **Besoin d'aide** | Toujours accessible : soignants, 3114, 15, 112, SMS 114. Effacement des données |

L'appli fonctionne hors ligne grâce au service worker.

## Confidentialité

**Aucune donnée de santé n'est envoyée au serveur.** L'humeur et les échelons sont stockés uniquement sur le téléphone (`localStorage`), les mémos vocaux aussi (IndexedDB). Ils ne quittent le téléphone que si le patient choisit de les partager. Le serveur ne sert que l'appli et l'annuaire public, et Caddy ne journalise pas les adresses IP.

« Trouver un centre » suit la même règle : l'annuaire des centres est téléchargé en entier et trié **sur le téléphone**. Ni la position, ni le motif de la recherche ne sont envoyés au serveur. Seule une adresse tapée à la main part vers le géocodeur public de l'IGN (`data.geopf.fr`), sans référent ni motif.

Les notes de **Mes séances** restent aussi sur le téléphone. La sauvegarde exportée est chiffrée (AES-GCM, clé dérivée du mot de passe par PBKDF2-SHA256, 310 000 itérations) : illisible sans le mot de passe, qui ne quitte jamais le téléphone et ne peut pas être retrouvé. Ce même chiffrement servira à une synchronisation entre appareils (V2), où le serveur ne stockerait que des données illisibles ; elle reste soumise aux conditions ci-dessous, y compris si les données sont chiffrées (point à faire valider).

Conséquence : la V1 n'a pas besoin d'un hébergeur certifié **HDS**. Dès que des données patient seront stockées côté serveur (comptes, communauté, partage avec les soignants), il faudra :
- un hébergement HDS (OVH propose des offres dédiées) ;
- une analyse d'impact RGPD (AIPD) ;
- l'accord de l'établissement.

## Architecture

```
frontend/   SvelteKit 3 + TypeScript, rendu statique (adapter-static), PWA
backend/    Rust (Axum) : sert la PWA + /api/health, /api/resources
  data/resources.json   annuaire (modifiable sans recompiler)
Dockerfile, docker-compose.yml   image et conteneur de l'appli
proxy/      reverse proxy Caddy commun au serveur (HTTPS auto, plusieurs domaines)
```

**Pour le design :** les couleurs, typos et arrondis sont tous dans `frontend/src/lib/theme.css` (thèmes clair et sombre). Les icônes de l'appli sont dans `frontend/static/icons/`. Pour régénérer les PNG : `node scripts/render-icons.cjs`.

## Développer

```bash
make dev-api     # terminal 1 — API sur :8080
make dev-web     # terminal 2 — PWA sur :5173
make test        # typecheck + tests Rust
```

Prérequis : Node 22, Rust stable.

## Déployer sur le serveur OVH

Un seul **Caddy** écoute sur les ports 80/443 du serveur. Il obtient les certificats HTTPS et envoie chaque domaine au bon conteneur :

```
Internet ──► Caddy (80/443) ──► clearsoken.touplitoui.me ──► conteneur clearsoken:8080
```

### 1. DNS

Chez ton registrar, crée un enregistrement **A** `clearsoken.touplitoui.me` vers l'IP du serveur.

### 2. Ports 80/443 libres

Rien d'autre ne doit écouter sur 80/443 : `sudo ss -tlnp | grep -E ':(80|443) '` ne doit rien afficher.

### 3. Lancer le proxy puis l'appli

```bash
cd /home/nico/dev
git clone https://github.com/nberard/clear-soken && cd clear-soken
cp proxy/.env.example proxy/.env && nano proxy/.env   # ton email
make proxy     # Caddy (crée aussi le réseau Docker "proxy")
docker login ghcr.io -u nberard   # une seule fois (voir « Image Docker » ci-dessous)
make deploy    # télécharge l'image et démarre Clear Soken (quelques secondes)
```

Vérifie : https://clearsoken.touplitoui.me (le certificat peut prendre une minute).

### Au quotidien

| Commande | Effet |
|---|---|
| `make deploy` | télécharge la dernière image (construite par GitHub Actions) et redémarre ; si ghcr.io est inaccessible, construit l'image sur le serveur |
| `make deploy TAG=sha-abc1234` | revient à la version d'un commit précis |
| `make update` | `git pull` (compose, `.env.example`) puis `make deploy` |
| `make build-local` | secours : construit l'image sur le serveur (plusieurs minutes) |
| `make restart` | après modification de `backend/data/resources.json` ou `centres-equipe.json` |
| `make centres` | force la mise à jour de l'annuaire addictologie (sinon `make deploy` s'en charge tous les 30 jours) |
| `make logs` | journaux de l'appli |
| `make proxy` | après modification de `proxy/Caddyfile` ou `proxy/.env` |
| `make portal-update` | publie la dernière version du portal (clearmind.studio) |
| `make proxy-check` | vérifie la config Caddy avant de recharger (sans couper les sites) |
| `make qr` | QR code à afficher dans le service (`sudo apt install qrencode`) |
| `make compte NOM=psycho [ROLES=pote,admin]` | crée un compte de pote ou change son mot de passe (voir « Comptes des potes ») |
| `make comptes` / `make compte-roles NOM=… ROLES=…` / `make compte-supprimer NOM=…` | liste, rôles, suppression |
| `make admin-cle CLE=cle.json` | ouvre l'espace admin (stats Instagram) avec la clé BigQuery (voir « Espace admin ») |

Pour ajouter un autre site plus tard : un nouveau bloc dans `proxy/Caddyfile`, le conteneur sur le réseau `proxy`, puis `make proxy`.

### Annuaire des centres d'addictologie

Rien à faire en plus : **`make deploy` met l'annuaire à jour tout seul** quand il manque, qu'il a plus de 30 jours ou que le script a changé. Il télécharge le fichier FINESS (data.gouv.fr) et écrit `backend/data/centres.json` (non versionné), avec leurs coordonnées (métropole et outre-mer) :

- CSAPA, consultations jeunes consommateurs (CJC), CAARUD ;
- séjours : post-cures (SMR addictologie), centres thérapeutiques résidentiels, communautés thérapeutiques ;
- services et cliniques d'addictologie (sevrage).

Ces deux derniers groupes n'ont pas de catégorie FINESS : le script les reconnaît à leur nom (« addictologie », « post-cure », « communauté thérapeutique »…). Un lieu au nom trop vague peut donc manquer : ajoute-le dans `centres-equipe.json`. Si data.gouv.fr ne répond pas, le déploiement continue avec l'ancien annuaire. `make centres` force la mise à jour (Python 3 du serveur, ou une image Docker Python s'il n'y en a pas).

Les associations nationales (Alcooliques Anonymes, Narcotiques Anonymes, Vie Libre, Croix Bleue, Alcool Assistance) sont affichées avec leur moteur de recherche de réunions (`frontend/src/lib/centres.ts`).

Les lieux que l'équipe recommande (groupe AA ou Vie Libre du quartier, post-cure partenaire, consultation hospitalière…) se mettent à la main dans `backend/data/centres-equipe.json`, puis `make restart`. Ils sont marqués « Conseillé par l'équipe » et remontent dans le classement :

```json
[{ "id": "chu-addicto", "nom": "Unité d'addictologie du CHU", "type": "autre", "adresse": "Bd de la Chantourne",
   "cp": "38700", "ville": "La Tronche", "tel": "04 76 00 00 00", "lat": 45.2, "lon": 5.75,
   "specialites": ["alcool"], "note": "Demander à l'équipe pour un rendez-vous rapide." }]
```

`type` : `csapa`, `cjc`, `caarud`, `hopital`, `residentiel` (post-cure, séjour), `association` ou `autre`. `specialites` (facultatif) : `alcool`, `cannabis`, `cocaine`, `opioides`, `tabac`, `jeux`, `autre`. Coordonnées : clic droit sur le lieu dans une carte.

### Image Docker (GitHub Actions → ghcr.io)

Le serveur ne compile rien. À chaque fusion dans `main`, GitHub Actions (`.github/workflows/image.yml`) lance les tests
(front et API), construit l'image et la publie sur GitHub Container Registry :

- `ghcr.io/nberard/clear-soken:latest` : dernière version de `main` ;
- `ghcr.io/nberard/clear-soken:sha-<commit>` : chaque version, pour revenir en arrière.

Sur une PR, l'image est construite (pour vérifier qu'elle compile) mais pas publiée.

**Une seule fois sur le serveur** : crée un jeton GitHub (Settings → Developer settings → Personal access tokens →
Tokens (classic), droit `read:packages` uniquement), puis `docker login ghcr.io -u nberard` avec ce jeton comme mot de
passe. Docker le garde dans `~/.docker/config.json`.

Secours sans GitHub Actions : `make build-local` sur le serveur, ou `make push` depuis ton PC (après `docker login ghcr.io`).

## À côté : comptes des potes

Des comptes pour **les amis du serveur**, pas pour les patients : l'appli patients reste sans compte et ne s'en sert
jamais. Ils ouvrent des services perso, à commencer par le portail des téléchargements de
[`transmission-stack`](https://github.com/nberard/transmission-stack) (`https://downloads.touplitoui.me`, rôle `pote`).

```bash
make compte-jeton                    # une seule fois : jeton COMPTES_JETON dans .env, redémarre l'appli
make compte NOM=psycho               # demande le mot de passe (2 fois) ; rôle « pote » par défaut
make compte NOM=nico ROLES=pote,admin
make comptes                         # liste les comptes et leurs rôles
make compte-supprimer NOM=psycho
```

- Stockés dans le volume Docker `comptes` (`/app/comptes/comptes.json`) : nom, hash **Argon2** du mot de passe, rôles.
  Pris en compte tout de suite, sans redémarrer.
- Les services vérifient un compte par `POST /api/comptes/verifier` (`{"nom", "mot_de_passe"}` → `{"nom", "roles"}`),
  avec `Authorization: Bearer COMPTES_JETON`. Sans jeton dans `.env`, la route est fermée. Caddy la bloque depuis
  Internet (`proxy/Caddyfile`, `make proxy` après mise à jour) : seuls les conteneurs du réseau `proxy` l'atteignent.

## À côté : espace admin (stats Instagram)

`https://clearsoken.touplitoui.me/admin/` : les stats Instagram que l'appli Instagram ne montre pas, pour les
comptes des potes qui ont le rôle **`admin`** (`make compte NOM=nico ROLES=pote,admin`). Sans lien avec l'appli
patients : pas de lien depuis l'appli, pas de barre de navigation, et le service worker ne met rien de l'admin en
cache sur le téléphone.

| Onglet | Ce qu'on y voit |
|---|---|
| **Top réels** | top 10 / 25 / tout, classé par likes authentiques, likes faux, % de faux, likes ou vues payés (boosts), likes ou vues organiques… Pour chaque réel : likes organiques / payés, authentiques / faux estimés, vues, dépense et coût par abonné des boosts |
| **Faux comptes** | abonnés faux estimés, % moyen de faux parmi les likers, et chaque compte analysé avec sa **probabilité d'être faux** et les raisons (pas de photo, aucune publication, suit des milliers de comptes…), filtrable par niveau |
| **Provenance** | pays des abonnés, part hors du marché visé (FR, BE, CH, CA par défaut) |

Les chiffres sont calculés par [`clearmind-tools`](https://github.com/nberard/clearmind-tools) (`data-platform/`,
marts `mart_instagram_*` et `mart_audience_pays`, mis à jour chaque nuit par Airflow) et lus dans **BigQuery**. Les
boosts viennent de l'API Marketing de Meta, les likers et profils de l'API privée Instagram (compte secondaire) :
voir « Instagram avancé » dans le README de `data-platform`.

### Mise en place (une fois)

1. Dans Google Cloud : un compte de service avec les rôles **BigQuery Data Viewer** et **BigQuery Job User**, et une
   clé JSON.
2. Sur le serveur : `git pull && make admin-cle CLE=chemin/vers/cle.json`. La clé est copiée dans `secrets/` (non
   versionné, lisible par l'appli seulement), `BQ_CLE` est renseigné dans `.env`, l'appli redémarre.
3. Un compte admin : `make compte NOM=nico ROLES=pote,admin`.

Si le dataset n'est pas `clearmind_or` (prod dbt), règle `BQ_DATASET` (et `BQ_PROJET`) dans `.env`.

**Sécurité** : connexion avec le mot de passe du compte (Argon2), cookie de session `HttpOnly`, `Secure`,
`SameSite=Strict`, limité à `/api/admin`, valable 12 h et gardé en mémoire seulement (un redémarrage déconnecte).
Après 10 mots de passe faux en 10 minutes, la connexion est suspendue. Le navigateur choisit une vue, jamais une
requête : l'API n'exécute que 4 requêtes écrites dans `backend/src/admin.rs`, plafonnées à 100 Mo lus chacune, avec
un cache de 10 minutes. Réponses en `Cache-Control: no-store`.

**Faire le ménage parmi les comptes suivis** : onglet Faux comptes → « Voir la liste ». Sur chaque compte, « Ouvrir dans
Instagram » ouvre le profil (pour ne plus le suivre), puis « Je ne le suis plus », « Faux » ou « Vrai compte » le retire de
la liste. Ces verdicts sont gardés dans `verdicts_instagram.json`, à côté des comptes (volume Docker `comptes`), et
l'emportent sur le pourcentage calculé. L'appli ne se désabonne de rien elle-même : le faire automatiquement demanderait de
connecter le compte Instagram principal, qu'Instagram bloquerait vite.

**Sans Google Cloud** (développement) : exporte les marts de la base DuckDB de démo de clearmind-tools, puis lance
l'API avec `ADMIN_DONNEES_DIR` :

```bash
python3 scripts/admin-donnees-duckdb.py ../clearmind-tools/data-platform/local/clearmind.duckdb admin-donnees/
ADMIN_DONNEES_DIR=admin-donnees make dev-api
```

### Sessions Claude (`/admin/sessions/`)

Toutes mes sessions Claude Code au même endroit, pour retrouver où j'ai parlé de quoi : titre, statut (en cours,
attend ma réponse, terminée…), ce que la session attend de moi, **mes messages** (avec les pièces jointes : images,
sons, vidéos, documents) et **ce qui en est sorti** (PR, artifacts, fichiers envoyés, branches). Recherche sur tout
(« airflow ovh », « Spotify », « mint-health »), filtres par statut et par type de pièce jointe ; le titre ouvre la
session sur claude.ai.

Le serveur ne peut pas lire les sessions Claude : c'est la session « observateur » qui les lit, génère l'index
(`scripts/sessions-claude-index.py`) et l'envoie à `POST /api/admin/claude/import` avec le jeton
`CLAUDE_INDEX_JETON`. Mise à jour chaque nuit, ou à la demande (« mets à jour l'index des sessions »). Des pièces
jointes, seuls le nom et le type sont gardés, pas le contenu ; les secrets évidents (jetons, mots de passe collés)
sont masqués.

Mise en place : `git pull && make deploy && make claude-jeton`, puis donner le jeton affiché à la session
observateur par son formulaire sécurisé. L'index est gardé dans `sessions_claude.json`, à côté des comptes (volume
Docker `comptes`), jamais dans git.

### Opportunités (`/admin/opportunites/`)

Les mails de ma recherche d'emploi triés pour moi : chaque mail est classé en **contact recruteur**, **alerte**
automatique (LinkedIn, Jobgether…), **démarche** (France Travail, formation) ou autre. Pour les recruteurs, un niveau de
**sérieux** (sérieux, à creuser, vague) d'après des indices visibles : salaire annoncé, poste précis, stack détaillée,
relance, recruteur interne (+) ou approche générique, ESN (−). La **localisation** est tirée du sujet et du texte, et
la **fraîcheur** de la date (contact direct : frais jusqu'à 3 semaines, périmé après 2 mois ; alerte : 10 et
30 jours). Les alertes répétées pour la même offre sont regroupées. Chaque mail garde mon suivi (à creuser, contacté,
entretien, écarté, archivé) et une note ; le titre ouvre le fil dans Gmail.

Le serveur ne lit pas Gmail : une session Claude reliée à Gmail relève les mails (sujet, expéditeur, date, court
extrait) et les envoie à `POST /api/admin/opportunites/import` avec `OPPORTUNITES_JETON` (à défaut
`CLAUDE_INDEX_JETON`). Les règles de classement sont dans `frontend/src/lib/opportunites.ts` et s'appliquent à
l'affichage : les corriger ne demande pas de réimport. Le relevé peut porter `zone_proche` (villes proches de chez
moi), pour marquer les postes « proche » ou « loin ». Relevé et suivi sont gardés dans `opportunites.json` et
`opportunites_suivi.json`, à côté des comptes, jamais dans git.

## À côté : tableau de bord santé perso (`mint-health/`)

Projet séparé, sans lien avec l'appli patients : synchro de **mes** données Google Health, Grafana et applet Linux Mint, publiés sur `https://health.touplitoui.me` derrière un mot de passe. Il n'entre pas dans l'image Docker de Clear Soken (`.dockerignore`) et le site Caddy n'est activé que par `make health-proxy`. Voir [`mint-health/README.md`](mint-health/README.md).

## À côté : mémoire perso multi-casquettes (`memoire/`)

Projet séparé lui aussi : un agent qui agrège mes conversations ChatGPT, Claude, Gemini et Mistral dans un arbre de contexte par casquette (pro, perso, santé…). Les casquettes privées (santé mentale) ne sont traitées que par un modèle local. Conteneur et base à part, hors de l'image Clear Soken, site Caddy activé par `make memoire-proxy`. Voir [`memoire/README.md`](memoire/README.md).

## À côté : Clearmind portal (site public)

La page publique `https://clearmind.studio` (dépôt [`kraken-portal`](https://github.com/nberard/kraken-portal) :
Instagram, Twitch, YouTube, et un bouton + QR code vers les rapports privés) est servie par le même Caddy,
directement depuis un clone du dépôt sur le serveur.

1. **DNS** : enregistrements **A** `clearmind.studio` et `www.clearmind.studio` vers l'IP du serveur (si le domaine
   pointe encore vers un autre hébergeur, le site y restera tant que le DNS n'est pas changé).
2. Dans `proxy/.env` : `PORTAL_HOST=clearmind.studio` et `PORTAL_DIR=/home/nico/dev/kraken-portal`.
3. `make portal-proxy` : clone le portal s'il n'est pas là, vérifie la config, recharge Caddy.
4. Mise à jour du contenu : `make portal-update` (simple `git pull`, sans redémarrage).

Le dossier `.git` et les fichiers de configuration du clone ne sont jamais servis.

## À côté : rapports Clearmind (site privé, perso)

Projet séparé, sans lien avec l'appli patients : les rapports d'activité produits par
[`clearmind-tools`](https://github.com/nberard/clearmind-tools) (`social_analytics/site_rapports.py`), consultables
sur `https://rapports.touplitoui.me/<lien secret>/`, sans mot de passe : seule l'adresse secrète ouvre le site. Le serveur ne reçoit **que les rapports** (HTML, PDF) :
les exports bruts restent sur le PC. Caddy sert simplement le dossier, sans journal d'accès et avec `noindex`.

```
PC : python site_rapports.py publier ──rsync/SSH──► serveur : /home/nico/clearmind-rapports ──► Caddy (lien secret) ──► rapports.touplitoui.me
```

### Mise en place (une fois)

1. **DNS** : enregistrement **A** `rapports.touplitoui.me` vers l'IP du serveur.
2. **Activer le site** : `git pull && make rapports-proxy`. La commande crée le lien secret (40 caractères
   aléatoires, dans `proxy/.env`), vérifie la config (`make proxy-check`) avant de recharger Caddy, puis **affiche le
   lien**. Toute autre adresse du sous-domaine répond 404.
3. **Sur le PC**, dans `clearmind-tools/social_analytics/.env` : `RAPPORTS_URL=<le lien affiché>` et
   `RAPPORTS_SERVEUR=nico@IP_DU_SERVEUR:/home/nico/clearmind-rapports`, puis `python site_rapports.py publier`.

| Commande | Effet |
|---|---|
| `make rapports-lien` | réaffiche le lien |
| `make rapports-qr` | QR code du lien (`qr-rapports.png` et dans le terminal) |
| `make rapports-nouveau-lien` | nouveau lien si l'ancien a circulé : l'ancien cesse aussitôt de marcher (mettre à jour `RAPPORTS_URL` sur le PC) |

Le lien donne accès à tout : ne le partage qu'avec qui doit lire les rapports (soignant). Il n'est transmis à aucun
site ouvert depuis un rapport (`Referrer-Policy: no-referrer`), n'apparaît dans aucun journal et le site n'est pas
indexé.

## À côté : « Ça me fait penser à… » (`ref/`, perso)

Projet séparé, sans lien avec l'appli patients : un carnet pour noter ce qu'on m'a dit (mot, phrase, situation) et la
référence que ça m'évoque (chanson, film, série…), avec la langue de chacun. Servi sur `https://ref.touplitoui.me`
derrière un mot de passe. Une page (`ref/index.html`) et un petit serveur Python (`ref/server.py`) qui garde tout dans
un fichier JSON (volume Docker `ref_data`). Le bouton « Chercher » demande des titres à Claude si
`ANTHROPIC_API_KEY` est renseigné dans `ref/.env`. Sans clé, il propose seulement des liens IMDb, YouTube, Spotify et
Google.

### Mise en place (une fois)

1. **DNS** : enregistrement **A** `ref.touplitoui.me` vers l'IP du serveur.
2. **Mot de passe** : dans `proxy/.env`, `REF_HOST`, `REF_AUTH_USER` et `REF_AUTH_HASH` (voir `proxy/.env.example` ;
   hash : `docker run --rm caddy:2 caddy hash-password --plaintext 'mot-de-passe'`).
3. `git pull && make ref-deploy` (crée `ref/.env` : ajoute la clé Claude si tu veux le bouton « Chercher »).
4. `make ref-proxy` : vérifie la config et recharge Caddy.

| Commande | Effet |
|---|---|
| `make ref-deploy` | reconstruit et redémarre (après `git pull` ou une modification de `ref/.env`) |
| `make ref-backup` | copie les références dans `ref/backups/` |
| `make ref-logs` | journaux du serveur |

Tests : `cd ref && python3 -m unittest test_server`.

## À côté : Le Cercle RPG (`ring/`, perso)

Projet séparé, sans lien avec l'appli patients : un petit jeu rétro (4 couleurs CGA) où mes proches sont des
personnages placés sur la roue du zodiaque, près de la maison de leur signe. Sur chaque fiche, j'associe des traits
(qui font varier 4 stats) et des profils **supposés** (neurotypique, TSA, TDAH, HPI, hypersensible, borderline,
bipolaire…), avec une note et les souvenirs communs tirés de ma chronologie. Ce sont des hypothèses de jeu, pas des
diagnostics. Servi sur `https://ring.touplitoui.me` derrière un mot de passe : une page (`ring/index.html`) et un petit
serveur Python (`ring/server.py`) qui garde la sauvegarde des fiches.

**Données.** Au lancement, le jeu demande une **URL de Google Sheet** (« signes astro »
pour les personnes et l'onglet Cercle, « Chronologie » en option), ou des **fichiers** CSV, TSV, JSON ou XLSX. Chaque
onglet est reconnu par ses en-têtes (1re colonne « Qui », « Signe Astro », ou colonnes « debut » et « libelle »). La
feuille doit être partagée « Tous les utilisateurs disposant du lien » : n'importe qui ayant l'adresse peut alors la lire.
Les lignes santé, traitement, substance, soin et « sensible » de la chronologie ne sont jamais chargées. Les données
lues sont gardées dans le navigateur et dans la sauvegarde du serveur (pour les retrouver sur un autre appareil).
Format JSON accepté : voir `ring/data.example.json` (aussi le bouton « Essayer avec l'exemple fictif »).

**Sauvegarde.** Chaque modification (traits, profils, notes, données chargées) est enregistrée automatiquement sur
le serveur (volume Docker `ring_data`), en plus du navigateur : vider le cache ou changer d'appareil ne fait plus rien
perdre. L'état de la sauvegarde s'affiche en haut de la page. Le serveur garde aussi les 30 dernières versions et la
dernière de chaque jour pendant 90 jours, et refuse d'écraser des fiches remplies par un état vide. Deux appareils
modifiés en même temps : les fiches changées de chaque côté sont fusionnées. Le copier-coller (Grimoire → Sauvegarde)
reste disponible, ainsi que « Importer un fichier » : un .json où plusieurs sauvegardes ont été collées à la suite
est accepté (la dernière lisible est importée). Un import s'ajoute aux fiches existantes et remplace celles du même nom.

### Mise en place (une fois)

1. **DNS** : enregistrement **A** `ring.touplitoui.me` vers l'IP du serveur.
2. **Mot de passe** : dans `proxy/.env`, `RING_HOST`, `RING_AUTH_USER` et `RING_AUTH_HASH` (voir `proxy/.env.example`).
3. `git pull && make ring-deploy` : construit et démarre le conteneur `ring`.
4. `make ring-proxy` : vérifie la config et recharge Caddy.

| Commande | Effet |
|---|---|
| `make ring-deploy` | reconstruit et redémarre, **à relancer après chaque `git pull`** (la page est dans l'image) |
| `make ring-backup` | copie la sauvegarde et ses versions dans `ring/backups/AAAA-MM-JJ/` |
| `make ring-logs` | journaux du serveur |

Restaurer une version : ouvrir un fichier de `ring/backups/…/backups/` (`v-*.json` ou `jour-*.json`), copier la valeur
de `assoc` et la coller dans Grimoire → Sauvegarde → « Importer le texte collé ». Tests : `cd ring && python3 -m
unittest test_server`.

## À côté : villes Git (`scripts/git_city.py`, perso)

Chaque dépôt devient une ville : un fichier est un bâtiment, une ligne un étage, un dossier un quartier. La page
montre l'évolution d'une itération (en général un `git pull`) : en vert les étages ajoutés, en rouge les démolis.
Servi sur `https://cities.touplitoui.me`, avec **le même identifiant et mot de passe que health**
(`HEALTH_AUTH_USER` / `HEALTH_AUTH_HASH`) : les pages montrent les noms de fichiers et les messages de commits, y
compris ceux des dépôts privés.

### Mise en place (une fois)

1. **DNS** : enregistrement **A** `cities.touplitoui.me` vers l'IP du serveur.
2. Dans `proxy/.env` : `CITIES_HOST=cities.touplitoui.me` et `CITIES_DIR=/home/nico/villes`.
3. `git pull && make cities-proxy` : crée le dossier, vérifie la config, recharge Caddy.
4. Copier le script à la racine du dossier des projets et indiquer où écrire les pages, par ex. dans `~/.bashrc` :
   `cp scripts/git_city.py ~/dev/` puis `export GIT_CITY_DIR=/home/nico/villes`.

| Commande (depuis `~/dev`) | Effet |
|---|---|
| `python3 git_city.py` | liste les dépôts trouvés |
| `python3 git_city.py clear-soken` | ville du dernier pull (`HEAD@{1}` → `HEAD`) |
| `python3 git_city.py clear-soken/ring` | seulement un dossier du dépôt |
| `python3 git_city.py clear-soken 2207303 c7a8a45` | entre deux commits |
| `python3 git_city.py --tous` | une ville par dépôt |
| `… --sans-histoire` | sans l'animation de construction (pages plus légères) |

Le bouton **▶ Construire** rejoue la construction depuis le premier commit (un commit toutes les 0,5 s, réglable, avec un curseur pour avancer ou reculer). Chaque génération met à jour `index.html`, la liste des villes. Rien à recharger : Caddy sert le dossier tel quel.

## Ma sortie (`/sortie/`)

Préparer une sortie de clinique, d'une semaine thérapeutique à plusieurs mois, **avec l'équipe soignante** :

1. **Le cadre** : date de sortie, attentes, durée totale, fréquence de changement de lieu.
2. **Les séjours** : pour chacun, ce qu'on y cherche (repos, sport, être entouré·e, nature, créer), le cadre, avec qui,
   le budget. L'appli prépare une **recherche Airbnb pré-remplie** (dates, budget, chambre chez l'habitant) : Airbnb
   n'ouvre pas la réservation aux applis tierces, c'est la personne qui réserve. Liens vers le CMP et les urgences
   psychiatriques proches de chaque lieu.
3. **Le filet de sécurité** : rendez-vous de suivi, traitement et ordonnance pour toute la durée, personne de
   confiance, signes d'alerte et ce qui aide, numéros d'urgence (3114, 15, 112).
4. **Le document pour le psychologue et le psychiatre** (`/sortie/export/`) : le plan, et en option l'humeur des
   30 derniers jours ; à imprimer ou à enregistrer en PDF. Il signale ce qui manque encore.

Comme le reste de l'appli, **tout reste sur le téléphone** : rien n'est envoyé au serveur. La logique est testée
sans navigateur : `cd frontend && npm test`.

## Prix des plans (`.env`)

Un seul prix de référence, par jour, dans `.env` à la racine (copie de `.env.example`). L'API calcule le
reste et le sert sur `/api/plans` ; la page `/offres/` l'affiche.

| Variable | Défaut | Rôle |
|---|---|---|
| `PRIX_JOUR_CENTIMES` | 2 | prix Premium par jour, en centimes |
| `ESSAI_JOURS` | 30 | essai gratuit de Premium |
| `REMISE_ANNUELLE_PCT` | 0 | remise sur le paiement annuel |
| `PRIX_PAQUET_CENTIMES` | 1300 | prix d'un paquet de cigarettes, pour la comparaison (humoristique) de `/offres/` |

Mois = jour × 365 / 12, an = jour × 365 − remise, arrondis au centime (2 → 0,61 €/mois, 7,30 €/an).
Free et Dev sont gratuits. Après un changement : `make deploy`. Aucun paiement n'est branché pour l'instant.

## Pistes V2

- Communauté d'anciens patients (groupes modérés, parrainage) : nécessite HDS, modération et protocole de crise
- Planning du service (ateliers, visites) saisi par l'équipe
- Annuaire géolocalisé par secteur (GEM, CMP, associations)
- Export PDF du journal d'humeur à montrer au psychiatre
- Notifications douces (rappel respiration, échelon du jour)

> Les ressources de l'annuaire sont des exemples nationaux. Elles doivent être validées par l'équipe soignante avant diffusion.
