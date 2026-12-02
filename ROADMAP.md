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
|---|---|---|
| Rechner | Raspberry Pi Zero 2 W | empfohlenes Modell, Raspberry Pi OS Trixie Lite (64 Bit, Ausweichlösung 32 Bit) |
| RFID-Leser | USB-Leser für EM4100 (125 kHz, meldet sich als Tastatur) | Treiber `generic_usb` |
| Soundkarte | Sabrent AU-MMSA (USB, Klinke 3,5 mm) | Standard-USB-Audio über PipeWire |
| Zubehör | USB-Hub mit Micro-USB-OTG-Adapter | nötig, da der Zero 2 W nur einen USB-Datenanschluss hat |

### Leistungsziele auf dem Zero 2 W

| Messgröße | Ziel |
|---|---|
| Einschalten bis erste Karte spielt | unter 30 s |
| Karte auflegen bis Ton | unter 1 s |
| CPU-Last im Leerlauf | unter 5 % |
| Web App | Bedienung ohne spürbare Verzögerung |

### Definition „stabil"

- Alle Punkte der Phasen 1 bis 6 sind erledigt.
- Die Python- und Web-App-Tests laufen in der CI grün.
- Die Leistungsziele sind auf der Zielhardware gemessen und erreicht.
- Die Installation auf einem frisch geflashten Zero 2 W läuft ohne manuelle Eingriffe durch.
- Ein Dauertest von mindestens einer Woche im normalen Gebrauch zeigt keine Abstürze.

## Phase 0: Fork arbeitsfähig machen

- [x] Standard-Branch des Forks auf `future3/develop`
- [x] GitHub Actions mit Schreibrecht aktiviert
- [x] Installer-Standardwerte (`GIT_USER`, `GIT_UPSTREAM_USER`) auf den Fork umgestellt
- [x] Release-Workflow für den Fork freigeschaltet
- [x] Links in Web App, Fehlerseiten, README und Installationsdoku auf den Fork umgestellt
- [x] Coveralls-Upload nicht mehr build-relevant (Fork ist dort nicht registriert)
- [x] Dependabot für Docker auf die tatsächlichen Dockerfile-Verzeichnisse gerichtet
- [ ] Erster CI-Lauf auf dem Fork grün, Web-App-Bundle wird veröffentlicht

## Phase 1: Verlässliche Basis

Testinfrastruktur

- [ ] Python-Testsuite läuft als Gesamtlauf grün (Tests ersetzen `jukebox.publishing` prozessweit)
- [ ] Tests für Kartendatenbank, MPD-Backend und Playlist-Erzeugung

Backend-Fehler

- [ ] MPD-Statusabfrage überlebt MPD-Fehler (stirbt derzeit dauerhaft beim ersten Fehler)
- [ ] Player-Status wird nicht ohne Sperre zwischen Threads geteilt
- [ ] Status wird nur bei Änderung veröffentlicht (derzeit alle 250 ms)
- [ ] `register_card` speichert `kwargs` statt `args`
- [ ] Podcasts: Timeout beim Abruf, korrekte Zeichensatz-Erkennung, Podcast-URLs in m3u
- [ ] Ordner mit Symlinks außerhalb der Bibliothek spielen wieder ab
- [ ] Warteschlange wird erst geleert, wenn die neue Playlist erfolgreich erstellt wurde
- [ ] Player-Status und Konfiguration werden nicht nur beim sauberen Herunterfahren gespeichert
- [ ] RDM6300-Setup-Skript: Syntaxfehler und Pfad `/boot/firmware/config.txt`

Web-App-Fehler

- [ ] Ordner-Karten nutzen `play_card` (Second Swipe) und spielen Unterordner ab
- [ ] Karten mit Aliasen außerhalb der Web-App-Liste lassen sich bearbeiten

Sicherheit

- [ ] ZeroMQ-RPC und -Publisher nur noch an `localhost` binden (Standard), extern per Konfiguration
- [ ] Musikbibliothek beim Start nicht mehr weltweit beschreibbar machen
- [ ] Konsolen-Logging im Dienstbetrieb auf `WARNING`

Leistung

- [ ] Messung auf dem Zero 2 W (Startzeit, Karte bis Ton, CPU im Leerlauf)
- [ ] Startzeit optimieren, wo die Messung es nötig macht

## Phase 2: Wiedergabe vollständig

- [ ] Wiedergabe-Optionen pro Ordner: Resume, Shuffle, Repeat (Playlist und Titel)
  - Ausgangspunkt: Upstream [#2331](https://github.com/MiczFlor/RPi-Jukebox-RFID/pull/2331), [#1946](https://github.com/MiczFlor/RPi-Jukebox-RFID/pull/1946)
- [ ] Second Swipe korrekt (abgelaufene Playlist, Album/Einzeltitel, rekursive Ordner)
  - Ausgangspunkt: Upstream [#2452](https://github.com/MiczFlor/RPi-Jukebox-RFID/pull/2452)
- [ ] Second Swipe in der Web App einstellbar, RPC-Setter im Backend
- [ ] Podcasts und Streams in der Web App abspielen und Karten zuweisen
- [ ] Wiedergabe ab Position in der Playlist (Upstream [#2702](https://github.com/MiczFlor/RPi-Jukebox-RFID/pull/2702))
- [ ] Nächster/vorheriger Ordner (Upstream [#2719](https://github.com/MiczFlor/RPi-Jukebox-RFID/pull/2719))
- [ ] Cover-Cache: Kollisionen und Leistung (Upstream [#2712](https://github.com/MiczFlor/RPi-Jukebox-RFID/pull/2712), [#2701](https://github.com/MiczFlor/RPi-Jukebox-RFID/pull/2701), [#2707](https://github.com/MiczFlor/RPi-Jukebox-RFID/pull/2707))
- [ ] Web App hängt nicht mehr (Upstream [#2676](https://github.com/MiczFlor/RPi-Jukebox-RFID/pull/2676))

## Phase 3: Konfiguration über die Web App

- [ ] Fehleranzeige und Verbindungsstatus in der Web App
- [ ] Einstellungsseite für die wichtigsten Optionen aus `jukebox.yaml`
- [ ] Systeminfo und Log-Anzeige, Debug-Logging ein/aus
- [ ] WLAN-Konfiguration
- [ ] Karten-Dialog: manuelle Karten-ID, Optionen pro Karte
- [ ] Optionaler Zugriffsschutz für Web App und API

## Phase 4: Spotify

- [ ] Spotify-Backend auf der neuen Player-Schnittstelle
  - Ausgangspunkt: Upstream [#2699](https://github.com/MiczFlor/RPi-Jukebox-RFID/pull/2699) (Web API und librespot)
- [ ] Spotify-Bibliothek in der Web App, Kartenzuweisung für Alben und Playlists
- [ ] Second Swipe und Resume auch für Spotify
- [ ] Installer-Option für Spotify
- [ ] Prüfen: Voraussetzungen der Spotify-API (Premium-Konto, App-Registrierung) und Last auf dem Zero 2 W

## Phase 5: Installation und Update

- [ ] Installer prüft Betriebssystem und Architektur vor dem Start
- [ ] Installer ist wiederholbar und überschreibt keine Benutzerkonfiguration
- [ ] Nicht-interaktive Installation (Upstream [#2704](https://github.com/MiczFlor/RPi-Jukebox-RFID/pull/2704))
- [ ] Kiosk-Modus unter Trixie (Upstream [#2709](https://github.com/MiczFlor/RPi-Jukebox-RFID/pull/2709))
- [ ] Update zwischen v3-Versionen mit Konfigurationsmigration
- [ ] Anleitung zum Umstieg von Version 2 (Karten, Audiodateien, Einstellungen)

## Phase 6: Release

- [ ] Test auf der Zielhardware (siehe Leistungsziele und Definition „stabil")
- [ ] Dokumentation aktualisiert (`documentation/developers/status.md` ist veraltet)
- [ ] Release-Checkliste
- [ ] Version 3.7.0 auf `future3/main`

## Später (nach dem stabilen Release)

- Displays (Upstream [#2720](https://github.com/MiczFlor/RPi-Jukebox-RFID/pull/2720))
- Aufnahme über Mikrofon (die Sabrent-Karte hat einen Mikrofoneingang)
- Weitere Quellen: Jellyfin, Tidal, Plex, Audiobookshelf
- WLAN an/aus per Karte, Weckerfunktion
