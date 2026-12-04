DOMAIN ?= clearsoken.touplitoui.me
IMAGE  ?= ghcr.io/nberard/clear-soken
TAG    ?= latest
export TAG

.PHONY: dev-api dev-web test proxy deploy update build-local restart logs qr push health-deploy health-proxy health-logs health-takeout memoire-deploy memoire-proxy memoire-import memoire-traiter memoire-logs rapports-proxy rapports-nouveau-lien rapports-lien rapports-qr proxy-check portal-proxy portal-update ref-deploy ref-proxy ref-logs ref-backup ring-deploy ring-proxy ring-logs ring-backup cities-proxy centres centres-auto compte compte-roles compte-supprimer comptes compte-jeton admin-cle claude-jeton

dev-api:          ## API Rust sur :8080
	cd backend && cargo run

dev-web:          ## PWA en dev sur :5173 (proxy /api -> :8080)
	cd frontend && npm run dev -- --host

test:
	cd frontend && npm run check
	cd backend && cargo test

# --- Serveur ---
proxy-check:      ## vérifie la config Caddy sans toucher au proxy en service
	cd proxy && docker compose run --rm --no-deps -T caddy caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile

proxy:            ## démarre/recharge le reverse proxy Caddy (80/443)
	cd proxy && docker compose up -d --force-recreate

deploy:           ## télécharge l'image construite par GitHub Actions et (re)démarre l'appli (TAG=sha-… pour une version précise)
	@[ -f .env ] || { cp .env.example .env && echo "-> .env créé depuis .env.example (prix des plans)"; }
	@if docker compose pull clearsoken; then \
	  docker compose up -d clearsoken; \
	elif [ "$(TAG)" != "latest" ]; then \
	  echo "-> image $(TAG) inaccessible : impossible de revenir à cette version sans ghcr.io"; exit 1; \
	else \
	  echo "-> image ghcr.io inaccessible (privée sans docker login ghcr.io -u nberard, ou réseau) : construction sur ce serveur"; \
	  docker compose up -d --build clearsoken; \
	fi
	@docker image prune -f >/dev/null
	@$(MAKE) -s centres-auto

update:           ## récupère la dernière version du dépôt (compose, .env.example) et redéploie
	git pull
	$(MAKE) deploy

build-local:      ## secours : construit l'image sur cette machine au lieu de la télécharger
	@[ -f .env ] || { cp .env.example .env && echo "-> .env créé depuis .env.example (prix des plans)"; }
	docker compose up -d --build clearsoken

CENTRES = backend/data/centres.json

centres:          ## (re)génère l'annuaire addictologie (CSAPA, post-cures, hôpitaux, CAARUD) depuis FINESS, puis redémarre
	@if command -v python3 >/dev/null; then python3 scripts/centres-finess.py; \
	  else docker run --rm -v "$(CURDIR):/w" -w /w python:3.12-slim python scripts/centres-finess.py; fi
	@if docker compose ps -q clearsoken 2>/dev/null | grep -q .; then docker compose restart clearsoken; fi

# Appelé par make deploy : régénère l'annuaire s'il manque, a plus de 30 jours ou si le script a changé.
# Un échec (data.gouv.fr injoignable) ne bloque pas le déploiement : l'ancien annuaire reste en place.
centres-auto:
	@if [ -z "$$(find $(CENTRES) -mtime -30 -newer scripts/centres-finess.py 2>/dev/null)" ]; then \
	  echo "-> mise à jour de l'annuaire des centres d'addictologie (FINESS)"; \
	  $(MAKE) -s centres || echo "-> annuaire non mis à jour (réessaie : make centres)"; \
	fi

restart:          ## après modification de backend/data/resources.json ou centres-equipe.json
	docker compose restart clearsoken

logs:
	docker compose logs -f --tail=100

qr:               ## QR code à imprimer pour le service (sudo apt install qrencode)
	qrencode -s 20 -m 2 -o qr-clearsoken.png "https://$(DOMAIN)/"
	@echo "-> qr-clearsoken.png"

# --- Comptes des potes (amis du serveur, jamais des patients), voir README « Comptes des potes » ---
COMPTE_CLI = docker compose exec -T clearsoken /app/clear-soken-api compte

compte:           ## crée un compte ou change son mot de passe : make compte NOM=psycho [ROLES=pote,admin]
	@[ -n "$(NOM)" ] || { echo "Indique le nom : make compte NOM=psycho [ROLES=pote]"; exit 1; }
	@docker compose ps -q clearsoken | grep -q . || { echo "Clear Soken ne tourne pas : make deploy d'abord"; exit 1; }
	@printf 'Mot de passe de %s : ' "$(NOM)"; stty -echo; read -r p1; stty echo; echo; \
	  printf 'Encore une fois : '; stty -echo; read -r p2; stty echo; echo; \
	  [ "$$p1" = "$$p2" ] || { echo "Les deux mots de passe diffèrent, rien n'a changé"; exit 1; }; \
	  printf '%s\n' "$$p1" | $(COMPTE_CLI) ajouter "$(NOM)" "$(or $(ROLES),pote)"

compte-roles:     ## change les rôles d'un compte : make compte-roles NOM=psycho ROLES=pote,admin
	@[ -n "$(NOM)" ] && [ -n "$(ROLES)" ] || { echo "make compte-roles NOM=psycho ROLES=pote"; exit 1; }
	@$(COMPTE_CLI) roles "$(NOM)" "$(ROLES)"

compte-supprimer: ## supprime un compte : make compte-supprimer NOM=psycho
	@[ -n "$(NOM)" ] || { echo "make compte-supprimer NOM=psycho"; exit 1; }
	@$(COMPTE_CLI) supprimer "$(NOM)"

comptes:          ## liste les comptes et leurs rôles
	@$(COMPTE_CLI) liste

admin-cle:        ## espace admin : installe la clé BigQuery (CLE=chemin/vers/cle.json) et redémarre l'appli
	@[ -n "$(CLE)" ] && [ -f "$(CLE)" ] || { echo "usage : make admin-cle CLE=chemin/vers/cle.json"; exit 1; }
	@[ -f .env ] || cp .env.example .env
	@mkdir -p secrets && sudo install -m 600 -o 10001 "$(CLE)" secrets/bigquery.json
	@if grep -q '^BQ_CLE=' .env; then sed -i 's|^BQ_CLE=.*|BQ_CLE=/app/secrets/bigquery.json|' .env; \
	  else echo "BQ_CLE=/app/secrets/bigquery.json" >> .env; fi
	@docker compose up -d clearsoken
	@echo "-> clé installée dans secrets/ (lisible par l'appli seulement). Pense à effacer la copie téléchargée."

compte-jeton:     ## crée le jeton COMPTES_JETON (.env) que présentent les services qui vérifient un compte
	@[ -f .env ] || cp .env.example .env
	@if grep -Eq '^COMPTES_JETON=[A-Za-z0-9]{32,}$$' .env; then echo "-> jeton déjà présent dans .env"; else \
	  s=$$(openssl rand -hex 32); \
	  if grep -q '^COMPTES_JETON=' .env; then sed -i "s/^COMPTES_JETON=.*/COMPTES_JETON=$$s/" .env; \
	  else echo "COMPTES_JETON=$$s" >> .env; fi; \
	  echo "-> nouveau jeton enregistré dans .env"; \
	  if docker compose ps -q clearsoken 2>/dev/null | grep -q .; then docker compose up -d clearsoken; fi; \
	fi

claude-jeton:     ## crée le jeton CLAUDE_INDEX_JETON (.env) qui permet à la session Claude d'envoyer l'index des sessions, et l'affiche
	@[ -f .env ] || cp .env.example .env
	@if grep -Eq '^CLAUDE_INDEX_JETON=[A-Za-z0-9]{32,}$$' .env; then echo "-> jeton déjà présent dans .env"; else \
	  s=$$(openssl rand -hex 32); \
	  if grep -q '^CLAUDE_INDEX_JETON=' .env; then sed -i "s/^CLAUDE_INDEX_JETON=.*/CLAUDE_INDEX_JETON=$$s/" .env; \
	  else echo "CLAUDE_INDEX_JETON=$$s" >> .env; fi; \
	  echo "-> nouveau jeton enregistré dans .env"; \
	  if docker compose ps -q clearsoken 2>/dev/null | grep -q .; then docker compose up -d clearsoken; fi; \
	fi
	@echo "Jeton à donner à la session Claude (formulaire sécurisé, jamais dans le chat) :"
	@grep '^CLAUDE_INDEX_JETON=' .env | cut -d= -f2

# --- Tableau de bord santé perso (mint-health), voir mint-health/README.md ---
HEALTH_COMPOSE = cd mint-health && docker compose -f docker-compose.yml -f docker-compose.server.yml

health-deploy:    ## build + démarrage de la synchro Google Health et de Grafana
	$(HEALTH_COMPOSE) up -d --build

health-proxy:     ## active https://$$HEALTH_HOST dans Caddy (sous-domaine, ex. health.touplitoui.me)
	rm -f proxy/sites/health.routes   # ancien format (sous /health du domaine Clear Soken)
	cp proxy/sites/health.caddy.example proxy/sites/health.caddy   # toujours à jour avec le dépôt
	$(MAKE) proxy

# zsh ne remplace pas « ~ » après « = » : on le fait ici (sinon Docker crée un dossier « ~ » vide dans le dépôt)
TAKEOUT_DIR = $(abspath $(patsubst ~%,$(HOME)%,$(TAKEOUT)))

health-takeout:   ## importe l'historique Google Fit d'un export Takeout : make health-takeout TAKEOUT=~/takeout [ESSAI=1]
	@[ -n "$(TAKEOUT)" ] || { echo "Indique le dossier des zips : make health-takeout TAKEOUT=~/takeout"; exit 1; }
	@[ -d "$(TAKEOUT_DIR)" ] || { echo "Dossier introuvable : $(TAKEOUT_DIR)"; exit 1; }
	$(HEALTH_COMPOSE) run --rm --no-deps --user "$$(id -u):$$(id -g)" -v "$(TAKEOUT_DIR):/takeout:ro" sync python -m healthsync.takeout /takeout $(if $(ESSAI),--essai)

health-logs:
	$(HEALTH_COMPOSE) logs -f --tail=100

# --- Mémoire perso (agent multi-casquettes), voir memoire/README.md ---
MEMOIRE_COMPOSE = cd memoire && docker compose

memoire-deploy:   ## build + démarrage de l'agent mémoire
	$(MEMOIRE_COMPOSE) up -d --build

memoire-proxy:    ## active https://$$MEMOIRE_HOST dans Caddy (mot de passe obligatoire)
	cp proxy/sites/memoire.caddy.example proxy/sites/memoire.caddy
	$(MAKE) proxy

memoire-import:   ## importe un export IA : make memoire-import FICHIER=~/conversations.zip [SOURCE=chatgpt]
	@[ -n "$(FICHIER)" ] || { echo "Indique le fichier : make memoire-import FICHIER=~/export.zip"; exit 1; }
	docker cp "$(abspath $(patsubst ~%,$(HOME)%,$(FICHIER)))" memoire:/tmp/import$(suffix $(FICHIER))
	docker exec memoire python -m memoire importer /tmp/import$(suffix $(FICHIER)) $(if $(SOURCE),--source $(SOURCE))

memoire-traiter:  ## classe et résume les conversations importées, puis refait l'arbre
	docker exec memoire python -m memoire traiter

memoire-logs:
	cd memoire && docker compose logs -f --tail=100

# --- Rapports Clearmind (site privé), voir README ---
RAPPORTS_HOST ?= rapports.touplitoui.me

rapports-proxy:   ## active le site des rapports (lien secret, sans mot de passe) dans Caddy et affiche le lien
	@d=$$(sed -n 's/^RAPPORTS_DIR=//p' proxy/.env); mkdir -p "$${d:-proxy/rapports}"
	@grep -Eq '^RAPPORTS_SECRET=[A-Za-z0-9]{32,}$$' proxy/.env || $(MAKE) -s rapports-nouveau-lien NO_RELOAD=1
	cp proxy/sites/rapports.caddy.example proxy/sites/rapports.caddy
	$(MAKE) proxy-check || { rm -f proxy/sites/rapports.caddy; echo "-> config rapports retirée, Caddy inchangé"; exit 1; }
	$(MAKE) proxy
	@$(MAKE) -s rapports-lien

rapports-nouveau-lien: ## crée un nouveau lien secret (l'ancien cesse de marcher) et recharge Caddy
	@s=$$(openssl rand -hex 20); \
	  if grep -q '^RAPPORTS_SECRET=' proxy/.env; then sed -i "s/^RAPPORTS_SECRET=.*/RAPPORTS_SECRET=$$s/" proxy/.env; \
	  else echo "RAPPORTS_SECRET=$$s" >> proxy/.env; fi; \
	  sed -i '/^RAPPORTS_AUTH_\(USER\|HASH\)=/d' proxy/.env; \
	  echo "-> nouveau lien secret enregistré dans proxy/.env"
	@[ -n "$(NO_RELOAD)" ] || $(MAKE) rapports-proxy   # recopie la config (lien secret), la vérifie et recharge

rapports-lien:    ## affiche le lien secret des rapports (à mettre dans RAPPORTS_URL côté PC)
	@grep -Eq '^RAPPORTS_SECRET=[A-Za-z0-9]{32,}$$' proxy/.env || { \
	  echo "Pas de lien secret valide dans proxy/.env : lance make rapports-nouveau-lien (crée le lien et recharge Caddy)"; exit 1; }
	@h=$$(sed -n 's/^RAPPORTS_HOST=//p' proxy/.env); s=$$(sed -n 's/^RAPPORTS_SECRET=//p' proxy/.env); \
	  echo; echo "  Lien des rapports : https://$${h:-$(RAPPORTS_HOST)}/$$s/"; \
	  echo "  Sur le PC, dans social_analytics/.env : RAPPORTS_URL=https://$${h:-$(RAPPORTS_HOST)}/$$s/"; \
	  echo "  Ne le partage qu'avec qui doit lire les rapports. QR code : make rapports-qr"; echo

rapports-qr:      ## QR code du lien secret (sudo apt install qrencode) — à garder pour soi
	@grep -Eq '^RAPPORTS_SECRET=[A-Za-z0-9]{32,}$$' proxy/.env || { \
	  echo "Pas de lien secret valide dans proxy/.env : lance make rapports-nouveau-lien (crée le lien et recharge Caddy)"; exit 1; }
	@h=$$(sed -n 's/^RAPPORTS_HOST=//p' proxy/.env); s=$$(sed -n 's/^RAPPORTS_SECRET=//p' proxy/.env); \
	  qrencode -s 20 -m 2 -o qr-rapports.png "https://$${h:-$(RAPPORTS_HOST)}/$$s/" && echo "-> qr-rapports.png"; \
	  qrencode -t ANSIUTF8 "https://$${h:-$(RAPPORTS_HOST)}/$$s/"

# --- Clearmind portal (site public, nberard/kraken-portal), voir README ---
portal-proxy:     ## active https://$$PORTAL_HOST (clone kraken-portal dans PORTAL_DIR si absent)
	@d=$$(sed -n 's/^PORTAL_DIR=//p' proxy/.env); \
	  [ -n "$$d" ] || { echo "Ajoute PORTAL_DIR=/home/nico/dev/kraken-portal dans proxy/.env"; exit 1; }; \
	  [ -d "$$d/.git" ] || git clone https://github.com/nberard/kraken-portal "$$d"
	cp proxy/sites/portal.caddy.example proxy/sites/portal.caddy
	$(MAKE) proxy-check || { rm -f proxy/sites/portal.caddy; echo "-> config portal retirée, Caddy inchangé"; exit 1; }
	$(MAKE) proxy

portal-update:    ## récupère la dernière version du portal (aucun redémarrage nécessaire)
	@d=$$(sed -n 's/^PORTAL_DIR=//p' proxy/.env); git -C "$$d" pull --ff-only

# --- « Ça me fait penser à… » (carnet de références perso, ref/), voir README ---
REF_COMPOSE = cd ref && docker compose

ref-deploy:       ## construit et (re)démarre le carnet de références (quelques secondes)
	@[ -f ref/.env ] || { cp ref/.env.example ref/.env && echo "-> ref/.env créé (ajoute ANTHROPIC_API_KEY pour le bouton Chercher)"; }
	$(REF_COMPOSE) up -d --build
	@docker image prune -f >/dev/null

ref-proxy:        ## active https://$$REF_HOST (mot de passe REF_AUTH_USER / REF_AUTH_HASH dans proxy/.env)
	@grep -Eq '^REF_AUTH_HASH=.?\$$2[aby]\$$' proxy/.env || { \
	  echo "Ajoute REF_HOST, REF_AUTH_USER et REF_AUTH_HASH dans proxy/.env (voir proxy/.env.example)"; exit 1; }
	cp proxy/sites/ref.caddy.example proxy/sites/ref.caddy
	$(MAKE) proxy-check || { rm -f proxy/sites/ref.caddy; echo "-> config ref retirée, Caddy inchangé"; exit 1; }
	$(MAKE) proxy

ref-logs:
	$(REF_COMPOSE) logs -f --tail=100

ref-backup:       ## copie les références dans ref/backups/refs-AAAA-MM-JJ.json
	@mkdir -p ref/backups
	docker cp ref:/data/refs.json ref/backups/refs-$$(date +%F).json && echo "-> ref/backups/refs-$$(date +%F).json"

# --- Le Cercle RPG (jeu perso, ring/), voir README ---
RING_COMPOSE = cd ring && docker compose

ring-deploy:      ## construit et (re)démarre le Cercle RPG (page + sauvegarde des fiches)
	$(RING_COMPOSE) up -d --build
	@docker image prune -f >/dev/null

ring-logs:
	$(RING_COMPOSE) logs -f --tail=100

ring-backup:      ## copie la sauvegarde des fiches (et ses versions) dans ring/backups/AAAA-MM-JJ/
	@mkdir -p ring/backups/$$(date +%F)
	docker cp ring:/data/. ring/backups/$$(date +%F)/ && echo "-> ring/backups/$$(date +%F)/ (state.json + backups/)"

ring-proxy:       ## active https://$$RING_HOST (mot de passe RING_AUTH_USER / RING_AUTH_HASH dans proxy/.env)
	@grep -Eq '^RING_AUTH_HASH=.?\$$2[aby]\$$' proxy/.env || { \
	  echo "Ajoute RING_HOST, RING_AUTH_USER et RING_AUTH_HASH dans proxy/.env (voir proxy/.env.example)"; exit 1; }
	cp proxy/sites/ring.caddy.example proxy/sites/ring.caddy
	$(MAKE) proxy-check || { rm -f proxy/sites/ring.caddy; echo "-> config ring retirée, Caddy inchangé"; exit 1; }
	$(MAKE) proxy

# --- Villes Git (cartes des projets, scripts/git_city.py), voir README ---
cities-proxy:     ## active https://$$CITIES_HOST (sert CITIES_DIR, mot de passe de health)
	@grep -Eq '^HEALTH_AUTH_HASH=.?\$$2[aby]\$$' proxy/.env || { \
	  echo "Ajoute HEALTH_AUTH_USER et HEALTH_AUTH_HASH dans proxy/.env (voir proxy/.env.example)"; exit 1; }
	@d=$$(sed -n 's/^CITIES_DIR=//p' proxy/.env); \
	  [ -n "$$d" ] || { echo "Ajoute CITIES_HOST et CITIES_DIR=/home/nico/villes dans proxy/.env"; exit 1; }; \
	  mkdir -p "$$d"
	cp proxy/sites/cities.caddy.example proxy/sites/cities.caddy
	$(MAKE) proxy-check || { rm -f proxy/sites/cities.caddy; echo "-> config cities retirée, Caddy inchangé"; exit 1; }
	$(MAKE) proxy

# --- Secours : construire sur le PC et publier sur ghcr.io (d'habitude, GitHub Actions s'en charge) ---
push:
	docker build --platform linux/amd64 -t $(IMAGE):latest .
	docker push $(IMAGE):latest
