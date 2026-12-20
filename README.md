# Smart Environment : surveillance et régulation de salles (IoT)

Plateforme IoT complète : trois salles simulées (capteurs de température, humidité et CO₂, ventilation commandable) envoient leurs mesures via MQTT.
Une passerelle edge les valide, une plateforme Node-RED calcule les états (normal / attention / critique), déclenche les alertes et régule la ventilation automatiquement.
Les données sont stockées dans InfluxDB et affichées sur un dashboard Node-RED 2.0. Tout se lance avec Docker Compose.

## Architecture

Simulateur Python → Mosquitto → Passerelle (Node-RED n°1) → Mosquitto → Plateforme (Node-RED n°2) → InfluxDB + Dashboard.

- Schéma : `docs/architecture.png`
- Captures des tests : `docs/captures/`

## Prérequis

- Docker Desktop (avec Docker Compose v2)
- Ports libres : 1880, 1881, 8086 (ne pas lancer deux copies du projet en même temps)
- Windows PowerShell (les commandes ci-dessous sont en PowerShell)

## Installation

Toutes les commandes se lancent depuis le dossier du projet (celui qui contient `docker-compose.yml`).

**1. Créer le fichier `.env`**

```powershell
Copy-Item .env.example .env
```

**2. Remplacer les `CHANGE_ME` des mots de passe et du token** (lettres et chiffres). Lancer cette commande 5 fois et placer chaque résultat dans `.env` :

```powershell
-join ((48..57)+(97..122) | Get-Random -Count 20 | % {[char]$_})
```

Variables concernées : `MQTT_PASS_SIM`, `MQTT_PASS_GW`, `MQTT_PASS_PF`, `INFLUX_PASS`, `INFLUX_TOKEN`.

**Ne pas modifier `NODERED_CREDENTIAL_SECRET`** : sa valeur est déjà dans `.env.example`. Elle est liée aux fichiers `flows_cred.json` livrés (références aux identifiants MQTT et InfluxDB des nœuds Node-RED). La changer empêcherait Node-RED de les relire.

**3. Générer les deux hash bcrypt** (obligatoire : sans cela, les connexions sont refusées).

Éditeur (mot de passe `123456`) :

```powershell
docker run --rm -it nodered/node-red node-red admin hash-pw
```

Taper `123456`, copier le hash obtenu (il commence par `$2b$`) dans `NR_ADMIN_HASH`.

Refaire la même commande en tapant `456789`, et copier le hash dans `NR_UI_HASH`.

Les hash doivent être **entre apostrophes simples** dans `.env`, par exemple :

```
NR_ADMIN_HASH='$2b$08$xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx'
NR_UI_HASH='$2b$08$yyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyy'
```

Aucune valeur `CHANGE_ME` ne doit rester dans `.env`.

## Lancement

```powershell
docker compose up -d --build
docker compose ps
```

La première construction prend quelques minutes. Attendre que `se-mosquitto` et `se-influxdb` soient `healthy` et que les 5 services soient `Up`. Les mesures apparaissent sur le dashboard en moins d'une minute.

## Adresses

| Service | URL |
|---|---|
| Dashboard | http://localhost:1880/dashboard/smart-env |
| Éditeur Node-RED (plateforme) | http://localhost:1880 |
| Éditeur Node-RED (passerelle) | http://localhost:1881 |
| InfluxDB | http://localhost:8086 |

Mosquitto n'est pas publié sur la machine hôte : on le teste avec `docker exec se-mosquitto ...`.

## Comptes de test (démonstration)

| Accès | Utilisateur | Mot de passe |
|---|---|---|
| Dashboard | `viewer` | `456789` |
| Éditeur Node-RED (plateforme et passerelle) | `admin` | `123456` |
| InfluxDB | valeur de `INFLUX_USER` | valeur de `INFLUX_PASS` (`.env`) |

Ces mots de passe en clair correspondent aux hash générés à l'étape 3. Ce sont des comptes de démonstration.

## Démonstration : provoquer une dégradation

Depuis le dashboard : bouton **Simuler dégradation** (salle 1). Ou en ligne de commande :

```powershell
$env:PF = (Select-String -Path .env -Pattern '^MQTT_PASS_PF=').Line.Split('=')[1]
docker exec se-mosquitto mosquitto_pub -h localhost -u platform -P $env:PF -t smartenv/sim/degrade -m "{\`"room\`":\`"salle1\`",\`"metric\`":\`"co2\`",\`"value\`":1800}"
```

Déroulement attendu : CO₂ > 1500 → état critique + alerte → ventilation ON (auto) → CO₂ < 800 → ventilation OFF → retour à « normal » (environ 1 minute). Les événements sont enregistrés dans InfluxDB.

Commande manuelle : le switch de chaque salle passe en mode « manuel » (la régulation automatique est suspendue) ; le bouton **Retour en auto** réactive la régulation.

## Tests (T1 à T9)

| # | Action | Attendu |
|---|---|---|
| T1 | `docker compose up -d --build` | tous les services Up |
| T2 | `docker exec se-mosquitto mosquitto_sub -h localhost -t "#" -C 1 -W 3` | connexion refusée (pas d'accès anonyme) |
| T3 | publier un JSON invalide sur `smartenv/raw/salle1/telemetry` (compte `simulator`) | message rejeté, système actif, erreur sur `smartenv/gateway/errors` |
| T4 | dégrader la salle 1 | état critique + alerte |
| T5 | observer la ventilation | commande ON automatique |
| T6 | attendre environ 1 minute | CO₂ < 800, commande OFF, retour à « normal » |
| T7 | InfluxDB, Data Explorer, bucket `smartenv` | `mesures`, `commandes`, `evenements` présents |
| T8 | `docker compose down` puis `docker compose up -d` | données conservées |
| T9 | switch manuel, puis « Retour en auto » | commande manuelle respectée, puis régulation auto |

Gestion d'erreur : `docker stop se-influxdb` puis `docker start se-influxdb` ; le système continue et les nœuds se reconnectent.

## Arrêt

```powershell
docker compose down        # arrête, conserve les données
docker compose down -v     # arrête et EFFACE tous les volumes
```

## Sécurité

- Mosquitto : `allow_anonymous false`, 3 comptes, ACL par topic (moindre privilège).
- Secrets uniquement dans `.env` (jamais dans le code) ; `.env.example` fourni.
- Chaque conteneur ne reçoit que ses variables.
- Éditeur et dashboard Node-RED protégés (mots de passe bcrypt).
- Port 1881 (passerelle) limité à `127.0.0.1`.
- Limite connue : MQTT sans TLS (réseau Docker interne).

## Dépannage rapide

| Problème | Solution |
|---|---|
| Un conteneur redémarre en boucle | `docker compose logs <service> --tail 30` |
| `not authorised` côté MQTT | vérifier les mots de passe dans `.env` et que `NODERED_CREDENTIAL_SECRET` n'a pas été modifié, puis `docker compose up -d --force-recreate` |
| Connexion refusée sur le dashboard ou l'éditeur | vérifier que `NR_ADMIN_HASH` et `NR_UI_HASH` sont de vrais hash (pas `CHANGE_ME`), entre apostrophes simples |
| Erreur InfluxDB `unauthorized` | un ancien volume garde un autre token : `docker compose down -v` puis `docker compose up -d --build` |
| Ports déjà utilisés | arrêter l'autre copie du projet (`docker compose down`) |
| `Unknown option` avec `mosquitto_pub` | variable `$env:PF` vide : la recharger dans la fenêtre |
| Dashboard vide | attendre 10 s, vérifier que `se-simulator` et `se-gateway` sont Up |