# Foodexam – persönliches Ernährungsprofil

Mobile Web-App mit 988 Lebensmitteln und Zubereitungen in zwölf Gruppen.

- Auswahl: Esse ich / Würde ich probieren / Kommt darauf an / Esse ich nicht
- Suche, Antwortfilter, Notizen zu Zubereitung und Konsistenz
- Eigene Lebensmittel, persönliche Rahmenbedingungen und Fortschritt
- Handyansicht mit großen Schaltflächen, Gruppenauswahl und 20 Einträgen pro Seite
- JSON-Export/-Import und Druckansicht
- **Benutzerkonten:** Angaben werden pro Benutzer in einer Datenbank auf dem Server
  gespeichert und sind auf jedem Gerät verfügbar, auf dem man sich anmeldet.
  Ohne Anmeldung funktioniert die App wie bisher nur im Browser.

Ein kleiner Python-Server (nur Standardbibliothek, keine Zusatzpakete) liefert die App
aus und speichert die Konten in SQLite. Basis: offizielles `python:3.13-alpine`-Image.
Der Container läuft als unprivilegierter Benutzer auf Port 8080.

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
Auf dem Handy dieselbe Adresse verwenden; das Gerät muss den Server über WLAN,
Heimnetz oder Tailscale erreichen können.

## Updates

```bash
cd /opt/docker/foodexam
sudo git pull --ff-only
sudo docker compose up -d --build
```

Die Datenbank liegt im Docker-Volume `foodexam_foodexam-data` und bleibt bei Updates,
Neustarts und `docker compose down` erhalten. **Niemals `docker compose down -v`
verwenden** – das löscht das Volume und damit alle Konten.

## Benutzerkonten

Oben rechts auf „Anmelden“ tippen, Benutzername und Passwort wählen, „Konto erstellen“.
Sind im Browser schon Angaben vorhanden, fragt die App, ob sie ins neue Konto übernommen
werden sollen. Danach wird jede Änderung automatisch im Konto gespeichert.

- Mehrere Geräte: überall mit demselben Konto anmelden. Wird ein Profil auf zwei Geräten
  gleichzeitig bearbeitet, lädt das Gerät mit dem älteren Stand den neuen Stand nach,
  statt ihn zu überschreiben.
- Passwort ändern und Konto löschen: über den Benutzernamen oben rechts.
- Es gibt keine E-Mail-Wiederherstellung. Ein vergessenes Passwort setzt der Betreiber zurück:

  ```bash
  cd /opt/docker/foodexam
  sudo docker compose exec ernaehrungsprofil python /app/server.py passwd BENUTZERNAME
  ```

  Existiert der Benutzer noch nicht, legt derselbe Befehl ihn an.
- Konten auflisten:

  ```bash
  sudo docker compose exec ernaehrungsprofil python /app/server.py users
  ```

- Neue Konten nur noch per Kommandozeile zulassen: in `.env` `ALLOW_REGISTRATION=false`
  setzen und `sudo docker compose up -d` ausführen. Sinnvoll, sobald alle Konten
  angelegt sind oder die App öffentlich erreichbar ist.

Sicherheit: Passwörter werden mit scrypt gehasht, Sitzungen laufen über ein
HttpOnly-Cookie (90 Tage), Anmeldeversuche werden nach 10 Fehlern je Benutzer für
15 Minuten gesperrt. Ohne HTTPS (z. B. `http://SERVER-IP:8098` im Heimnetz) werden
Passwörter unverschlüsselt im lokalen Netz übertragen; über einen Cloudflare-Tunnel
mit HTTPS ist die Verbindung verschlüsselt.

## Datensicherung

Konsistente Kopie der Datenbank erstellen und auf den Host holen:

```bash
cd /opt/docker/foodexam
sudo docker compose exec ernaehrungsprofil python /app/server.py backup /data/sicherung.sqlite3
sudo docker compose cp ernaehrungsprofil:/data/sicherung.sqlite3 ./foodexam-$(date +%F).sqlite3
```

Zurückspielen (Container gestoppt, Sicherungsdatei im aktuellen Ordner):

```bash
sudo docker compose stop
sudo docker run --rm -v foodexam_foodexam-data:/data -v "$PWD":/backup alpine \
  sh -c 'cp /backup/foodexam-DATUM.sqlite3 /data/foodexam.sqlite3 && rm -f /data/foodexam.sqlite3-wal /data/foodexam.sqlite3-shm && chown 10001:10001 /data/foodexam.sqlite3'
sudo docker compose start
```

Zusätzlich kann jeder Benutzer über „Profil sichern“ eine JSON-Datei herunterladen.
Persönliche Sicherungen nicht ins Repo laden.

## Netzwerk und Port

Die Compose-Datei verwendet ausdrücklich `network_mode: bridge`. Damit nutzt sie
Dockers vorhandenes Bridge-Netz und benötigt kein weiteres Subnetz. Das umgeht
den Fehler `all predefined address pools have been fully subnetted`.

Optional `.env.example` nach `.env` kopieren und bearbeiten:

```dotenv
PORT=8098
BIND_ADDRESS=0.0.0.0
ALLOW_REGISTRATION=true
```

Für einen lokalen Reverse Proxy oder einen direkt auf dem Host laufenden
Cloudflare-Tunnel kann `BIND_ADDRESS=127.0.0.1` gesetzt werden.
Das Tunnel-Ziel ist dann `http://localhost:8098`; der direkte LAN-Zugriff ist dann deaktiviert.
Bei cloudflared in einem Container bezeichnet localhost diesen Container,
nicht den Host. Im Standard-Bridge-Netz gibt es keine Namensauflösung über den
Dienstnamen; als Tunnel-Ziel dann z. B. `http://SERVER-IP:8098` (mit
`BIND_ADDRESS=0.0.0.0`) oder cloudflared mit `network_mode: host` betreiben.
Bei öffentlicher Erreichbarkeit `ALLOW_REGISTRATION=false` setzen oder zusätzlich
Cloudflare Access vorschalten, damit Fremde keine Konten anlegen können.

## Browserspeicher ohne Konto

Ohne Anmeldung bleiben Antworten und Notizen ausschließlich im jeweiligen Browser
(localStorage). Domain, Port und Protokoll bestimmen den Speicherort: HTTP-IP und
HTTPS-Domain besitzen getrennte Browserstände. Browserdaten löschen oder Privatmodus
kann zum Verlust führen. Übernahme von einer alten Profilseite:

1. Auf dem bisher verwendeten Gerät und im bisherigen Browser die alte Profilseite öffnen.
2. „Profil sichern“ wählen und die JSON-Datei speichern.
3. Die neue Adresse öffnen, anmelden und über „Profil laden“ die Datei importieren.

## Betrieb

```bash
cd /opt/docker/foodexam
sudo docker compose ps                  # Status und Healthcheck
sudo docker compose logs --tail=100     # Protokoll
sudo docker compose restart             # Neustart
sudo docker compose build --pull && sudo docker compose up -d   # Basisimage aktualisieren
sudo docker compose down                # Stoppen (Daten bleiben erhalten)
```

Ohne Compose alternativ:

```bash
docker build -t ernaehrungsprofil:local .
docker run -d --name ernaehrungsprofil --restart unless-stopped \
  -p 8098:8080 -v foodexam-data:/data --read-only --tmpfs /tmp:size=16m,mode=1777 \
  --cap-drop ALL --security-opt no-new-privileges:true ernaehrungsprofil:local
```

## Aufbau

- `public/`: vollständige App, ohne Build-Schritt
- `server.py`: Auslieferung der App, Konto-API (`/api/…`), Healthcheck und Verwaltungsbefehle
- `Dockerfile`: Python Alpine, unprivilegierter Benutzer, interner Port 8080, Datenbank unter `/data`
- `compose.yaml`: Portfreigabe, Volume für die Datenbank, schreibgeschütztes Dateisystem
- `.env.example`: optionale Host-, Port- und Registrierungs-Einstellungen
- `.dockerignore`: nur Dockerfile, `server.py` und `public/` gelangen in den Build-Kontext

## Validierung

Image-Build, Containerstart, Healthcheck und Erhalt der Datenbank über
`docker compose down`/`up` wurden in der Entwicklungsumgebung geprüft, ebenso Registrierung,
Anmeldung, Speichern, Laden auf einem zweiten Gerät, Konfliktschutz, Übernahme der
Browserdaten und Abmelden im Browser (Playwright).
