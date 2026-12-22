# Roadmap: Version 3 auf dem Fork bis zum stabilen Release

Dieser Fork (`julffers/RPi-Jukebox-RFID`) entwickelt Version 3 eigenständig weiter.
Es wird vorerst nichts an Upstream (`MiczFlor/RPi-Jukebox-RFID`) zurückgegeben.
Code aus Upstream (Commits und offene Pull Requests) wird übernommen, wo er passt.

Ausgangspunkt: `future3/develop` von Upstream, Version 3.7.0-alpha (Stand August 2026).

## Ziel

Ein stabiles Release 3.7.0, das auf der Zielhardware flüssig läuft und alle unten
geplanten Funktionen enthält.

### Zielhardware

| Komponente | Modell | Unterstützung in v3 |
| --- | --- | --- |
| Rechner | Raspberry Pi Zero 2 W | empfohlenes Modell, Raspberry Pi OS Trixie Lite (64 Bit, Ausweichlösung 32 Bit) |
| RFID-Leser | USB-Leser für EM4100 (125 kHz, meldet sich als Tastatur) | Treiber `generic_usb` |
| Soundkarte | Sabrent AU-MMSA (USB, Klinke 3,5 mm) | Standard-USB-Audio über PipeWire |
| Zubehör | USB-Hub mit Micro-USB-OTG-Adapter | nötig, da der Zero 2 W nur einen USB-Datenanschluss hat |

Diese Hardware läuft bereits mit Version 2. Genutzt werden dort Ordnerkarten für lokale Musik,
Spotify und Webradio sowie Befehlskarten. Der Umstieg erfolgt auf einer zweiten SD-Karte,
die v2-Karte bleibt als Rückfallebene unverändert.

### Vergleichsmessung mit Version 2

Zurückgestellt. Bis dahin gelten die festen Leistungsziele unten als Maßstab.
Wird die Messung nachgeholt, dann auf derselben Hardware und mit denselben Messgrößen;
Version 3 muss dann mindestens so gut abschneiden wie Version 2.

### Leistungsziele auf dem Zero 2 W

| Messgröße | Ziel |
| --- | --- |
| Einschalten bis erste Karte spielt | unter 30 s |
| Karte auflegen bis Ton | unter 1 s |
| CPU-Last im Leerlauf | unter 5 % |
| Web App | Bedienung ohne spürbare Verzögerung |

### Definition „stabil"

- Alle Punkte der Phasen 1 bis 6 sind erledigt.
- Die Python- und Web-App-Tests laufen in der CI grün.
- Die Leistungsziele sind auf der Zielhardware gemessen und erreicht.
- Die Installation auf einem frisch geflashten Zero 2 W läuft ohne manuelle Eingriffe durch.
- Die bestehenden v2-Daten (Karten, Ordnereinstellungen, Befehlskarten) sind übernommen und funktionieren.
- Ein Dauertest von mindestens einer Woche im normalen Gebrauch zeigt keine Abstürze.

## Phase 0: Fork arbeitsfähig machen

- [x] Standard-Branch des Forks auf `future3/develop`
- [x] GitHub Actions mit Schreibrecht aktiviert
- [x] Installer-Standardwerte (`GIT_USER`, `GIT_UPSTREAM_USER`) auf den Fork umgestellt
- [x] Release-Workflow für den Fork freigeschaltet
- [x] Links in Web App, Fehlerseiten, README und Installationsdoku auf den Fork umgestellt
- [x] Geerbte GitHub Actions aufgeräumt: kein Coveralls-Upload (Fork ist dort nicht registriert), keine
  wöchentlichen Läufe ohne Änderung, Installationstests ohne die Aktion `tj-actions/docker-run`
- [x] Dependabot für Docker auf die tatsächlichen Dockerfile-Verzeichnisse gerichtet
- [x] Erster CI-Lauf auf dem Fork grün, Web-App-Bundle wird veröffentlicht

## Phase 1: Verlässliche Basis

Testinfrastruktur

- [x] Python-Testsuite läuft als Gesamtlauf grün (Tests ersetzten `jukebox.publishing` prozessweit)
- [x] Tests für Kartendatenbank, MPD-Statusabfrage, `play_folder` und Playlist-Erzeugung
- [x] Tests für Second Swipe im MPD-Backend
- [x] Tests für den RFID-Leser-Thread (Same-ID-Delay, Wiederholkarten, unbekannte Karten, Stop,
  Kartenentfernung, Tastencodes des USB-Lesers). Behoben: Absturz ohne `card_removal_action` in `rfid.yaml`

Backend-Fehler

- [x] MPD-Statusabfrage überlebt MPD-Fehler (starb dauerhaft beim ersten Fehler)
- [x] Player-Status wird als unveränderliche Momentaufnahme an andere Threads gegeben
- [x] Status wird nur bei Änderung veröffentlicht (vorher alle 250 ms)
- [x] `register_card` speichert `kwargs` statt `args`
- [x] Podcasts: Timeout beim Abruf, Zeichensatz-Fallback, Podcast-URLs in m3u, einzeilige Feeds
- [x] Ordner mit Symlinks außerhalb der Bibliothek spielen wieder ab (`..` bleibt verboten)
- [x] Warteschlange wird erst geleert, wenn die neue Playlist erfolgreich erstellt wurde
- [x] Player-Status und Konfiguration werden laufend gespeichert, alle Zustandsdateien atomar
- [x] RDM6300-Setup-Skript: Syntaxfehler und Pfad `/boot/firmware/config.txt`

Web-App-Fehler

- [x] Ordner-Karten nutzen `play_card` (Second Swipe) und spielen Unterordner ab
- [x] Karten mit Aktionen, die die Web App nicht kennt, werden angezeigt und lassen sich ersetzen

Sicherheit

- [x] ZeroMQ-RPC und -Publisher nur noch an `localhost` binden (Standard), extern per Konfiguration
  - Überholt: ZeroMQ ist entfernt (Upstream [#2725](https://github.com/MiczFlor/RPi-Jukebox-RFID/pull/2725)),
    alle Clients nutzen die HTTP-API auf Port 5556
  - Mit Passwort weisen sich die Kommandozeilen-Werkzeuge mit `shared/settings/api_token` aus
- [x] Rechte der Musikbibliothek beim Start nur noch ändern, wo sie abweichen (weniger SD-Schreibzugriffe)
  - Entscheidung: gemeinsame Schreibrechte bleiben, weil Jukebox, MPD und Samba unter demselben Benutzer laufen
- [x] Konsolen-Logging im Dienstbetrieb auf `WARNING`

Leistung

- [ ] Messung auf dem Zero 2 W (Startzeit, Karte bis Ton, CPU im Leerlauf)
- [ ] Startzeit optimieren, wo die Messung es nötig macht

## Phase 2: Wiedergabe vollständig

- [x] Wiedergabe-Optionen pro Ordner im Backend: Resume, Shuffle, Repeat (Playlist und Titel)
  - gleiche Namen und Werte wie `folder.conf` aus Version 2 (RESUME, SHUFFLE, LOOP, SINGLE)
  - wie in Version 2 spielt ein Ordner ohne Optionen mit allen Optionen aus, ein zu Ende gespielter Ordner
    beginnt bei Resume wieder von vorn
  - RPC: `get_folder_settings`, `set_folder_settings`
- [x] Wiedergabe-Optionen pro Ordner in der Web App (Ordneransicht, Schaltfläche „Wiedergabe-Optionen“)
- [x] Second Swipe korrekt: zu Ende gespielter Ordner, Album oder Einzeltitel dazwischen,
  Play/Pause startet im gestoppten Zustand, neue Option `nothing` (Karte ignorieren wie in Version 2)
- [x] Second Swipe per RPC einstellbar (`get_second_swipe_action`, `set_second_swipe_action`)
- [x] Second Swipe in der Web App einstellbar (Einstellungen)
- [x] Podcasts und Streams in der Web App abspielen und Karten zuweisen (über ihren Ordner, wie Ordnerkarten in v2)
- [x] Webradio- und Podcast-Ordner in der Web App anlegen (`livestream.txt`, `podcast.txt` wie in v2)
- [x] Wiedergabe ab Position in der Playlist per RPC (Upstream [#2702](https://github.com/MiczFlor/RPi-Jukebox-RFID/pull/2702))
- [x] Nächster/vorheriger Ordner als Befehl und Karte (Idee aus Upstream [#2719](https://github.com/MiczFlor/RPi-Jukebox-RFID/pull/2719), neu umgesetzt)
- [x] Cover-Cache: Kollisionen und Leistung (Upstream [#2712](https://github.com/MiczFlor/RPi-Jukebox-RFID/pull/2712), [#2701](https://github.com/MiczFlor/RPi-Jukebox-RFID/pull/2701), [#2707](https://github.com/MiczFlor/RPi-Jukebox-RFID/pull/2707))
- [x] Web App hängt nicht mehr: MPD-Timeout, Warnung bei langsamen Aufrufen (aus Upstream [#2676](https://github.com/MiczFlor/RPi-Jukebox-RFID/pull/2676), der Rest ist durch die HTTP-API überholt)

## Phase 2b: Übernahme der Daten aus Version 2

- [x] Import-Werkzeug für eine v2-Installation (SD-Karte oder Kopie von `shared/` und `settings/`)
  - Ordnerkarten aus `shared/shortcuts/<Karten-ID>` als `play_card`
    - Webradio (`livestream.txt`) und Podcasts (`podcast.txt`) nutzen in v3 dasselbe Dateiformat
    - Spotify (`spotify.txt`) braucht das Spotify-Backend aus Phase 3
  - Befehlskarten aus `settings/rfid_trigger_play.conf` auf v3-Befehle abbilden, nicht abbildbare melden
  - `folder.conf` der Audio-Ordner (Resume-Position, Shuffle, Repeat)
  - globale Einstellungen: Max-/Startlautstärke, Lautstärkeschritt, Idle-Shutdown, Second-Swipe-Verhalten
  - Probelauf ohne Schreiben mit Bericht, was übernommen wird
  - Umgesetzt: `tools/run_import_v2.sh`, Anleitung in `documentation/builders/import-v2.md`.
    Nicht abbildbar sind WLAN-, Aufnahme- und Playlist-Karten (`CMDPLAYCUSTOMPLS`) sowie die Mindestlautstärke
- [x] Fehlende v3-Befehle für alle v2-Befehlskarten ergänzen (u. a. Stop, Mute, feste Lautstärke,
  Spulen ±15 s, Zufallsordner/-titel, Neustart der Playlist, Sleep-Timer mit festen Zeiten)
- [ ] Prüfen auf der Zielhardware: liefert der USB-Leser unter v3 dieselben Karten-IDs wie unter v2

## Phase 3: Spotify

- [x] Spotify-Backend auf der neuen Player-Schnittstelle
  - Übernommen aus Upstream [#2699](https://github.com/MiczFlor/RPi-Jukebox-RFID/pull/2699):
    librespot als Spotify-Connect-Empfänger, Web API (PKCE, kein Client-Secret) für Bibliothek und Steuerung
- [x] Ordner mit `spotify.txt` (Format aus Version 2, z. B. `spotify:playlist:…`) abspielen,
  damit importierte v2-Karten unverändert funktionieren
  - Auch alte Playlist-URIs (`spotify:user:…:playlist:…`) und `open.spotify.com`-Links
  - Spotify-Ordner in der Web App anlegen (Dialog Webradio / Podcast)
  - Nächster, vorheriger und zufälliger Ordner schließen Spotify-Ordner ein
- [x] Spotify-Bibliothek in der Web App, Kartenzuweisung für Alben und Playlists (aus #2699)
- [x] Second Swipe und Resume auch für Spotify-Ordner, ebenso Shuffle, Loop und Single
  - Nebenbei behoben: Stop (Karte oder Wechsel zu Spotify) setzte die Resume-Position lokaler Ordner
    auf den Anfang des Titels zurück
- [x] Installer-Option für Spotify (aus #2699)
- [x] librespot-Binärdateien im Fork veröffentlichen (Workflow `build_librespot.yml`, Release `librespot-builds`
  für amd64, arm64 und armv7, Prüfsummen stimmen mit `installation/librespot-checksums.sha256` überein)
- [x] Schutz vor der Spotify-Sperre (aus dem endgültigen #2699): seltener abfragen, `Retry-After` beachten.
  Lokale Musik spielt auch, wenn Spotify gesperrt oder offline ist
- [x] Spotify verbinden ohne SSH-Tunnel (Spotify-Teil aus Upstream [#2727](https://github.com/MiczFlor/RPi-Jukebox-RFID/pull/2727))
- [ ] Entscheidung: librespot behalten oder auf Spotify Soloist wechseln
  (Upstream [#2726](https://github.com/MiczFlor/RPi-Jukebox-RFID/pull/2726), [#2728](https://github.com/MiczFlor/RPi-Jukebox-RFID/pull/2728)), nach Vergleich auf dem Zero 2 W.
  Soloist braucht einen persönlichen API-Schlüssel, und jede Version läuft 90 Tage nach dem Build ab
- [ ] Prüfen auf der Zielhardware: Spotify-Konto verbinden, v2-Spotify-Karten, Last auf dem Zero 2 W
  - Voraussetzungen: Spotify Premium und eine eigene App im Spotify Developer Dashboard (Client ID)

## Phase 4: Konfiguration über die Web App

- [x] Fehleranzeige und Verbindungsstatus in der Web App
  - Banner, wenn die Phoniebox nicht erreichbar ist (nach 2 s, damit kurze Neustarts nicht aufblinken)
  - Meldung bei fehlgeschlagenen Aktionen mit der Fehlermeldung des Backends
- [x] Einstellungsseite für die wichtigsten Optionen aus `jukebox.yaml`
  - Karte „Weitere Einstellungen“: Startlautstärke, Start-/Ausschaltton und deren Lautstärke,
    „Weiter“ am Listenende, Sprache der Ansagen, Bluetooth-Umschaltung und -Tasten, WLAN-Stromsparen
  - Feste Liste im Backend (`jukebox/box_settings.py`), jeder Wert wird geprüft und sofort
    gespeichert; Optionen, die erst nach einem Neustart wirken, bieten „Jetzt neu starten“ an
  - Neu: `jingle.play_startup_sound` / `play_shutdown_sound` schalten die Töne ab, ohne den Pfad zu verlieren
- [x] Systeminfo und Log-Anzeige, Debug-Logging ein/aus
  - Seite Einstellungen → „Systeminfo und Protokoll“: Gerät, Betriebssystem, Versionen, Laufzeit,
    Speicher, Last, Stromversorgung (Unterspannung), nicht gestartete Plugins
  - Die letzten 300 Zeilen von `app.log` oder `errors.log`, mit Filter und Kopieren für Fehlerberichte
  - Debug-Meldungen in `app.log` nur auf Wunsch (`logging.debug` in `jukebox.yaml`, Standard aus),
    spart Schreibzugriffe auf die SD-Karte
- [x] WLAN-Konfiguration
  - Karte „WLAN“ in den Einstellungen: gespeicherte WLANs, hinzufügen (aus der Suche oder von Hand,
    auch offen oder versteckt), entfernen, zu einem gespeicherten WLAN wechseln
  - Über NetworkManager (`nmcli`, mit `sudo`); ein neues WLAN wird nur gespeichert, nicht sofort verbunden,
    damit die Web App erreichbar bleibt. Das Hotspot-Profil und das aktive WLAN sind geschützt
  - Auf der Zielhardware prüfen (im Container gibt es kein NetworkManager)
- [x] Karten-Dialog: manuelle Karten-ID, Optionen pro Karte
  - Karten-ID von Hand eingeben, wenn keine Karte gescannt wurde (z. B. IDs der alten Phoniebox),
    „Andere Karte“ wechselt die ID; bereits registrierte Karten werden angezeigt
  - Schalter „Sofort wiederholen“ (`ignore_same_id_delay`) und „Beim Entfernen nichts tun“
    (`ignore_card_removal_action`), beim Bearbeiten aus der Kartendatenbank geladen
- [x] Optionaler Zugriffsschutz für Web App und API
  - Passwort in den Einstellungen (scrypt-Hash in `jukebox.yaml`), Anmeldeseite, Sitzungs-Cookie
    (HttpOnly, SameSite) für ein halbes Jahr; neues Passwort beendet alle anderen Sitzungen
  - Zentrale Prüfung im API-Server für alle `/api/v1`-Pfade inkl. WebSocket; Sperre nach 10 Fehlversuchen
  - Offenes `/logs`-Verzeichnis in nginx entfernt, Logs jetzt über `/api/v1/logs/…` (geschützt)
  - Doku: [Settings in the Web App](documentation/builders/webapp-settings.md), auch für vergessene Passwörter

## Phase 5: Installation und Update

- [x] Installer prüft Betriebssystem und Architektur vor dem Start
  - Debian/Raspberry Pi OS 13 (Trixie) oder neuer, ARM (amd64 nur in der CI), nicht als root,
    mindestens 1 GB frei; bricht ab, bevor etwas verändert wird (`SKIP_SYSTEM_CHECK=true` für Entwickler)
- [x] Installer ist wiederholbar und überschreibt keine Benutzerkonfiguration
  - Findet der Installer eine Installation, fragt er: Aktualisieren (Standard), Neuinstallation mit
    Sicherung oder Abbruch; nicht-interaktiv über `EXISTING_INSTALL_ACTION=keep|backup|remove`
  - „Aktualisieren“ installiert die Software neu und übernimmt `shared/` (Einstellungen, Karten,
    Audiodateien, Playlists) und die Python-Umgebung; `jukebox.yaml`/`logger.yaml` werden nie überschrieben
  - Ein schon eingerichteter RFID-Leser wird nur auf Nachfrage neu eingerichtet
- [x] Nicht-interaktive Installation (Upstream [#2704](https://github.com/MiczFlor/RPi-Jukebox-RFID/pull/2704))
  - Übernommen und angepasst: ohne IPv6-Option, mit Spotify-Optionen (`SETUP_SPOTIFY`, `SPOTIFY_CLIENT_ID`, …)
  - CI: interaktive Installation, danach nicht-interaktiv darüber (keep) und Update, mit Prüfung der Daten
- [x] Kiosk-Modus unter Trixie (Upstream [#2709](https://github.com/MiczFlor/RPi-Jukebox-RFID/pull/2709))
  - Übernommen; Paket und Befehl `chromium`, wiederholbare Einrichtung; in der CI mitinstalliert
- [x] Update zwischen v3-Versionen mit Konfigurationsmigration
  - `installation/update-jukebox.sh`: führt den Installer der neuen Version mit den gespeicherten
    Optionen (`shared/settings/install_options.env`) ohne Fragen aus, behält `shared/` und den Leser
  - Migration (`jukebox/config_migration.py`) beim Start der Jukebox und im Installer: schrittweise
    über `config_version`, ändert nur, was ein Schritt vorsieht; Sicherung der alten Datei daneben
  - 3.6 → 3.7: `playermpd` → `player.plugin`, `websocket_port` → `api.port`, Fade-out-Timer,
    neue Schlüssel, `jb.pulse.event` → `jb.audio.event`; Test: die migrierten 3.6-Vorgaben
    ergeben genau die 3.7-Vorgaben
- [x] Anleitung zum Umstieg von Version 2 (auf Basis des Import-Werkzeugs aus Phase 2b)
  - [Update](documentation/builders/update.md): Update, Rückgängig machen, Umstieg von Version 2 Schritt für Schritt
- [x] Herunterfahren und Ausschaltton zuverlässig (Upstream [#2693](https://github.com/MiczFlor/RPi-Jukebox-RFID/pull/2693))

## Phase 6: Release

- [ ] Test auf der Zielhardware (siehe Leistungsziele und Definition „stabil")
- [ ] Dokumentation aktualisiert (`documentation/developers/status.md` ist veraltet)
- [ ] Release-Checkliste
- [ ] Version 3.7.0 auf `future3/main`

## Später (nach dem stabilen Release)

- Displays (Upstream [#2720](https://github.com/MiczFlor/RPi-Jukebox-RFID/pull/2720))
- Aufnahme über Mikrofon (die Sabrent-Karte hat einen Mikrofoneingang), Vorlage: Upstream [#2731](https://github.com/MiczFlor/RPi-Jukebox-RFID/pull/2731)
- Weitere Quellen: Jellyfin, Tidal, Plex, Audiobookshelf
- WLAN an/aus per Karte, Weckerfunktion
