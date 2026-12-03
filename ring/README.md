# Le Cercle RPG (`ring/`)

Jeu perso, servi sur `https://ring.touplitoui.me` derrière un mot de passe. Voir la section « Le Cercle RPG » du
README principal pour la mise en place.

- `server.py` : sert la page et garde la sauvegarde (`GET` / `PUT /api/state`, versions dans `/data/backups/`) ;
  `test_server.py` pour ses tests. Ouverte sans ce serveur (fichier statique, page Claude), la page garde tout dans
  le navigateur seulement.
- `index.html` : tout le jeu (carte canvas 320×200, fiches, grimoire, écran de chargement). Seules dépendances : les
  polices Google et, uniquement pour un fichier XLSX, SheetJS chargé depuis cdnjs.
- `data.example.json` : personnages fictifs (bouton « Essayer avec l'exemple fictif »).
- Aucune vraie donnée dans ce dossier (`data.json` est ignoré par git par sécurité).

## Entrées acceptées

- **URL de Google Sheet** partagé par lien : le jeu lit en CSV les onglets `Perso`, `Cercle`, `Chronologie` (et celui
  du `gid` de l'URL) via `docs.google.com/…/gviz/tq?tqx=out:csv`.
- **Fichiers** CSV / TSV / point-virgule, JSON, XLSX / ODS (tous les onglets).

Chaque tableau est reconnu par sa ligne d'en-tête :

| Tableau | Reconnu par | Colonnes lues |
|---|---|---|
| personnes | 1re colonne « Qui » | Qui, date de naissance, heure, signe, ascendant, sexe, type de relation |
| cercle | 1re colonne « Signe Astro » | signe, connexions signe ♂, ascendant ♂, signe ♀, ascendant ♀ |
| chronologie | colonnes « debut » et « libelle » | debut, fin, type, libelle, personne, visibilite |

JSON : soit `{"persons": [...], "cercle": {...}, "events": [...]}` (voir `data.example.json`), soit un tableau de
lignes avec en-tête, soit un tableau d'objets.

Un souvenir est relié à un perso par la colonne `personne`, ou si son prénom apparaît dans le libellé. Le jeu écarte
toujours les types santé, traitement, substance, soin et la visibilité « sensible » (y compris la visibilité par défaut
du type, comme dans l'onglet Aide de « Chronologie »).

## Relation

Quand « moi » est à côté d'un perso, un bouton « Relation avec … » (ou la touche R) affiche une note de
compatibilité, façon site d'astrologie : un score global avec son verdict (de « Choc des planètes » à « Âmes
jumelles »), des domaines (Amitié, Communication, Complicité, Confiance, Projets à deux, et Amour — le score de couple —
seulement pour les contacts hors famille), le point fort, le point faible et le pourquoi. Chaque domaine pèse **astro 1/4, profils 1/4, traits 1/2** :

- astro : éléments des signes (même élément, complémentaires feu/air et terre/eau, opposés…), ascendants à 30 %,
  plus un petit bonus selon le domaine (l'air pour la communication, la terre pour la confiance…) ;
- profils : profils en commun (affirmé compte double de supposé), bonus quand les deux sont neuroatypiques ;
- traits : traits partagés, proximité des stats, niveau des deux sur les stats du domaine, traits complémentaires
  (sociable / timide…) et quelques bonus par domaine (drôle, gamer, geek pour la complicité ; loyal pour la confiance…).

Le score brut tombe presque toujours entre 45 et 65 ; son écart à 50 est donc multiplié par 1,5 (60 → 65, 40 → 35,
borné entre 0 et 100). Les bonus de traits sont plafonnés à ±12 par domaine, et une paire complémentaire ne compte
que si elle est vraiment partagée entre les deux (l'un sociable sans être timide, l'autre timide sans être sociable) pour que les relations se distinguent. Le bouton « Couleurs : relation » colore chaque perso selon son
score global avec « moi », par tranche de 5 (rouge sombre sous 30, jaune vers 50, vert, cyan, bleu, puis violet à 80, magenta à 85, rose à 90 et blanc à 95 et plus),
avec au centre de la roue la légende : une bande des couleurs, et par-dessus, en transparence, la répartition des
scores du cercle (barres par tranche de 5 et courbe) ; « Couleurs : éléments » revient aux couleurs feu / eau / air / terre.

Sous la carte, le **classement des relations** liste le top 10 et le bottom 5 (score global, couleur de la tranche) ;
un clic ouvre la relation. En dessous, la **moyenne des scores par signe** et **par ascendant** des persos (avec le
nombre de persos) ; toucher un signe filtre la carte et le grimoire sur ce signe.

Une info manquante (signe, profils ou traits vides) compte pour 50 : remplir sa propre fiche « Moi » rend les scores
plus justes.

Tester en local : `cd ring && RING_DATA=/tmp/ring/state.json python3 server.py` puis http://localhost:8000.
