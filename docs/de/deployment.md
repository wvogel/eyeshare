# Deployment

## Voraussetzungen

- Docker und Docker Compose v2
- OIDC-Provider (Entra ID, Keycloak, Google, …)
- **Ein TLS-terminierender Reverse-Proxy vor `oauth2-proxy`.** Der
  Compose-Stack spricht intern nur HTTP; HTTPS wird außerhalb terminiert.
  [Nginx Proxy Manager](https://nginxproxymanager.com/) ist die einfachste
  Lösung und hängt sich sauber an das `shared-npm`-Docker-Netzwerk, dem
  `oauth2-proxy` beitritt. Caddy, Traefik, nginx oder jeder andere
  Reverse-Proxy, der TLS terminieren und an ein Docker-Netzwerk weiterleiten
  kann, funktioniert genauso.
- Das gemeinsame Docker-Netzwerk für den Reverse-Proxy (einmalig anlegen):

  ```sh
  docker network create shared-npm
  ```

  Valkey läuft innerhalb des Compose-Stacks und benötigt kein externes
  Netzwerk.

## Eine Instanz

```sh
git clone <dein-remote> eyeshare && cd eyeshare
cp .env.example .env
cp oauth2-proxy.env.example oauth2-proxy.env
# beide Dateien anpassen
docker compose up -d --build
```

Den Reverse-Proxy für deine Domain auf den `oauth2-proxy`-Container auf
Port `80` zeigen.

## Mehrere Instanzen auf einem Host

Jede Instanz liegt in einem eigenen Verzeichnis mit eigener `.env`:

```
/opt/eyeshare-team-a/
  .env                  # EYESHARE_TITLE=Team A Files
                        # EYESHARE_OAUTH2_CONTAINER_NAME=oauth2-eyeshare-team-a
  oauth2-proxy.env
  data/files/

/opt/eyeshare-team-b/
  .env                  # EYESHARE_TITLE=Team B Files
                        # EYESHARE_OAUTH2_CONTAINER_NAME=oauth2-eyeshare-team-b
  oauth2-proxy.env
  data/files/
```

Docker Compose nutzt den Verzeichnisnamen als Projektnamen und isoliert
die Netzwerke dadurch automatisch. Der `app`-Service hat pro Projekt
denselben internen Namen; nur `oauth2-proxy` braucht über den ganzen Host
hinweg einen eindeutigen Container-Namen (gesteuert über
`EYESHARE_OAUTH2_CONTAINER_NAME`).

## CI/CD

`deploy.sh` ist das Skript, das jeder Deployment-Host beim Webhook-Trigger
ausführt. Es:

1. zieht `main` und setzt das Working-Tree hart zurück,
2. ruft `docker compose down --remove-orphans` auf,
3. baut ohne Cache neu,
4. startet den Stack mit `--remove-orphans` zur Sicherheit.

Die GitLab-Pipeline (siehe `.gitlab-ci.yml`) lässt `ruff` und `pytest`
laufen und iteriert anschließend über jede `DEPLOY_WEBHOOK*`-Variable mit
POST. Pro Instanz eine solche Variable anlegen.

## Upgrade

```sh
git pull
docker compose up -d --build --remove-orphans
```

Vor einem Minor-Upgrade in den [CHANGELOG](../../CHANGELOG.md) schauen —
Breaking Changes stehen dort.

## Backups

`data/files/` auf jedem Host sichern. Die App hat keine Datenbank. Der
Session-Zustand liegt im Docker-Volume `valkey-data` und kommt durch
erneutes Anmelden zurück — muss also nicht gesichert werden.
