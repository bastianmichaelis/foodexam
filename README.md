# Foodexam – persönliches Ernährungsprofil

Mobile Web-App mit 988 Lebensmitteln und Zubereitungen in zwölf Gruppen.

- Auswahl: Esse ich / Würde ich probieren / Kommt darauf an / Esse ich nicht
- Suche, Antwortfilter, Notizen zu Zubereitung und Konsistenz
- Eigene Lebensmittel, persönliche Rahmenbedingungen und Fortschritt
- Handyansicht mit großen Schaltflächen, Gruppenauswahl und 20 Einträgen pro Seite
- JSON-Export/-Import und Druckansicht

## Docker starten

Voraussetzung: Git, Docker Engine und Docker Compose Plugin.
Für eine neue Installation in einem noch nicht vorhandenen Zielordner:

```bash
sudo git clone https://github.com/bastianmichaelis/foodexam.git /opt/docker/foodexam
cd /opt/docker/foodexam
sudo docker compose config --quiet
sudo docker compose up -d --build
sudo docker compose ps
curl -fsS http://127.0.0.1:8098/healthz
```

Aufrufen: `http://SERVER-IP:8098`. Der Healthcheck liefert `ok`.
Wenn die ZIP-Version schon läuft, diese vor dem Start der Git-Version mit
`docker compose down` in ihrem bisherigen Ordner stoppen, damit Port 8098 frei ist.
Eine vorhandene `.env` bei Bedarf in den neuen Ordner übernehmen.

## Netzwerk und Port

Die Compose-Datei verwendet ausdrücklich `network_mode: bridge`. Damit nutzt sie
Dockers vorhandenes Bridge-Netz und benötigt kein weiteres Subnetz. Das umgeht
bei diesem einzelnen Webserver den Fehler `all predefined address pools have been fully subnetted`.
Andere Container im selben Bridge-Netz teilen dieses Netz; automatische Namensauflösung
zwischen Compose-Diensten wird hier nicht benötigt.

Optional `.env.example` nach `.env` kopieren und bearbeiten:

```dotenv
PORT=8098
BIND_ADDRESS=0.0.0.0
```

Für einen lokalen Reverse Proxy oder einen direkt auf dem Host laufenden
Cloudflare-Tunnel kann `BIND_ADDRESS=127.0.0.1` gesetzt werden.
Das Tunnel-Ziel ist dann `http://localhost:8098`.
Bei cloudflared in einem Container bezeichnet localhost diesen Container,
nicht den Host. Dafür muss ein passender Netzwerkzugang eingerichtet werden.
Die App enthält keine Anmeldung. Für privaten Zugriff über eine öffentliche Domain
kann zum Beispiel Cloudflare Access vorgeschaltet werden.

## Daten und Übernahme

Antworten und Notizen bleiben ausschließlich im jeweiligen Browser (localStorage).
Es gibt keine serverseitige Datenbank und keine automatische Gerätesynchronisierung.
Ein Container-Volume ist daher nicht nötig. Der Server liefert nur die App aus.

Auf der bisherigen Profilseite „Profil sichern“ wählen; auf der neuen Adresse
„Profil laden“ verwenden. Domain, Port und Protokoll bestimmen den Browser-Speicherort.
Bei gleicher Adresse und gleichem Browser bleiben Antworten auch nach Container-Updates
bestehen. Browserdaten löschen oder Privatmodus kann zum Verlust führen.
Regelmäßig eine JSON-Sicherung herunterladen; diese persönlichen Dateien nicht ins Repo laden.
Eigene Lebensmittel lassen sich auch bei HTTP-Zugriff über eine LAN-IP ergänzen.

## Updates und Betrieb

```bash
cd /opt/docker/foodexam
sudo git pull --ff-only
sudo docker compose up -d --build
sudo docker compose logs --tail=100
```

Basisimage aktualisieren:

```bash
sudo docker compose build --pull
sudo docker compose up -d
```

Neustart: `sudo docker compose restart`.
Stoppen: `sudo docker compose down`.

## Aufbau

- `public/`: vollständige App, ohne Build-Schritt
- `Dockerfile`: Nginx Alpine, als Benutzer nginx auf internem Port 8080
- `nginx.conf`: statische Auslieferung, Komprimierung und Healthcheck
- `compose.yaml`: Portfreigabe, Neustart, Healthcheck aus dem Image, schreibgeschütztes Dateisystem
- `.env.example`: optionale Host-/Port-Einstellungen

## Validierung

JavaScript-Syntax, 988 Einträge, eindeutige Lebensmittel-IDs und Paketstruktur wurden geprüft.
Der Image-Build der ZIP-Version wurde auf dem Zielserver erfolgreich ausgeführt;
dessen Start scheiterte zunächst an erschöpften Docker-Netzwerkpools.
Die enthaltene Bridge-Konfiguration adressiert diesen Fehler.
Ein vollständiger Container-Starttest war in der Entwicklungsumgebung mangels Docker nicht möglich.
