# Foodexam – persönliches Ernährungsprofil

Mobile Web-App mit 988 Lebensmitteln und Zubereitungen in zwölf Gruppen.
Ein kleiner Nginx-Webserver liefert die App aus. Kein Node.js, keine Datenbank und
kein zusätzlicher App-Server nötig. Basis: offizielles `nginx:stable-alpine`-Image
(https://hub.docker.com/_/nginx). Der Container läuft als Benutzer nginx auf Port 8080.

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

### Alternative: Installation per ZIP-Paket

ZIP auf den Server übertragen, z. B. mit WinSCP oder vom Rechner aus
(`SERVER-IP` und Benutzer anpassen):

```bash
scp ernaehrungsprofil-docker.zip sebs@SERVER-IP:/home/sebs/
```

Per SSH entpacken und starten. Das ZIP enthält den Ordner `ernaehrungsprofil-docker`.

```bash
sudo apt-get update
sudo apt-get install -y unzip
unzip /home/sebs/ernaehrungsprofil-docker.zip -d /home/sebs/
sudo mkdir -p /opt/docker/ernaehrungsprofil
sudo cp -a /home/sebs/ernaehrungsprofil-docker/. /opt/docker/ernaehrungsprofil/
cd /opt/docker/ernaehrungsprofil
grep -q 'network_mode: bridge' compose.yaml || \
  sudo sed -i 's/^    restart: unless-stopped$/&\n    network_mode: bridge/' compose.yaml
sudo docker compose config --quiet
sudo docker compose up -d --build
sudo docker compose ps
```

Ältere ZIP-Pakete enthalten `network_mode: bridge` noch nicht; die `grep`/`sed`-Zeile
ergänzt es (siehe „Netzwerk und Port“). Updates erfolgen hier durch ein neues ZIP;
die Git-Installation ist dafür bequemer.

### Alternative: ohne Compose

```bash
docker build -t ernaehrungsprofil:local .
docker run -d --name ernaehrungsprofil --restart unless-stopped \
  -p 8098:8080 --read-only --tmpfs /tmp:size=16m,mode=1777 \
  --cap-drop ALL --security-opt no-new-privileges:true ernaehrungsprofil:local
```

`docker run` nutzt ohne weitere Angabe ebenfalls das Standard-Bridge-Netz.

Auf dem Handy dieselbe Adresse verwenden; das Gerät muss den Server über WLAN,
Heimnetz oder Tailscale erreichen können.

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
Mit `BIND_ADDRESS=127.0.0.1` ist der direkte LAN-Zugriff deaktiviert.
Bei cloudflared in einem Container bezeichnet localhost diesen Container,
nicht den Host. Im Standard-Bridge-Netz gibt es keine Namensauflösung über den
Dienstnamen; als Tunnel-Ziel dann z. B. `http://SERVER-IP:8098` (mit
`BIND_ADDRESS=0.0.0.0`) oder cloudflared mit `network_mode: host` betreiben.
Die App enthält keine Anmeldung. Für privaten Zugriff über eine öffentliche Domain
kann zum Beispiel Cloudflare Access vorgeschaltet werden.

## Daten und Übernahme

Antworten und Notizen bleiben ausschließlich im jeweiligen Browser (localStorage).
Es gibt keine serverseitige Datenbank und keine automatische Gerätesynchronisierung.
Ein Container-Volume ist daher nicht nötig. Der Server liefert nur die App aus.

Antworten übernehmen:

1. Auf dem bisher verwendeten Gerät und im bisherigen Browser die alte Profilseite öffnen.
2. „Profil sichern“ wählen und die JSON-Datei speichern.
3. Die neue Serveradresse öffnen und über „Profil laden“ die Datei importieren.

Domain, Port und Protokoll bestimmen den Browser-Speicherort: HTTP-IP und HTTPS-Domain
besitzen getrennte Browserstände. Für konsistente Nutzung möglichst eine feste Adresse wählen.
Andere Geräte synchronisieren sich nicht automatisch; dafür JSON exportieren/importieren.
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
- `.dockerignore`: nur Dockerfile, nginx.conf und `public/` gelangen in den Build-Kontext

## Validierung

Quellstand der App: 18b390c8fb3ba390187f5269854f54cc413eae8c, ergänzt um eine lokale
ID-Erzeugung für eigene Lebensmittel beim HTTP-Zugriff über eine LAN-IP.
JavaScript-Syntax, 988 Einträge, eindeutige Lebensmittel-IDs und Paketstruktur wurden geprüft.
Der Image-Build der ZIP-Version wurde auf dem Zielserver erfolgreich ausgeführt;
dessen Start scheiterte zunächst an erschöpften Docker-Netzwerkpools.
Die enthaltene Bridge-Konfiguration adressiert diesen Fehler.
Ein vollständiger Container-Starttest war in der Entwicklungsumgebung mangels Docker nicht möglich.
