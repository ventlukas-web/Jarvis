# J.A.R.V.I.S.

Dein persönlicher KI-Assistent für Windows und macOS – eigenes App-Fenster, Sprachein- und -ausgabe, Browser-Steuerung, Website-Bau und PC-Steuerung. Denkt **lokal und gratis mit Ollama** (z. B. Gemma 4) oder mit der **Claude API**.

## Was er kann

| Bereich | Beispiele |
|---|---|
| **Sprache** | „Jarvis“ sagen → er hört zu und antwortet laut. Oder einfach tippen. |
| **Browser** | Seiten öffnen, klicken, Formulare ausfüllen, recherchieren, Websuche |
| **Google Maps** | „Jarvis, such Cafés in Graz ohne Website“ → Name, Bewertung, Adresse, Telefon |
| **Websites** | „Bau eine Landingpage für die Rösterei“ → fertige HTML-Seite + Vorschau |
| **PC – Vollzugriff** | Maus & Tastatur steuern wie ein Mensch, Bildschirm sehen, jedes Programm bedienen, Dateien auf dem ganzen PC suchen/lesen/schreiben/verschieben, Papierkorb, Programme beenden, Zwischenablage, Shell-Befehle, Systeminfo |
| **Mails** | Entwürfe im Mailprogramm öffnen – senden tust du selbst |
| **Gedächtnis** | „Merk dir, dass …“ – bleibt über Neustarts erhalten |

## Installation

Voraussetzungen: **Python 3.11+**, **Google Chrome oder Edge** (App-Fenster + Spracherkennung), **Git** (für Auto-Update) und entweder **Ollama** mit einem Modell (gratis, `ollama run gemma4:12b`) oder ein **Claude API-Key** von console.anthropic.com.

```bash
git clone https://github.com/ventlukas-web/Jarvis.git
cd Jarvis
```

- **Windows:** `install.bat` doppelklicken, danach immer `start.bat`
- **macOS:** im Terminal einmal `bash install.sh`, danach `start.command` doppelklicken

Jarvis öffnet sich als **eigenes App-Fenster** (ohne Browserleisten). Beim ersten Start Mikrofon erlauben – fertig. Unter Windows legt `start.bat` eine **Jarvis-Verknüpfung mit Icon auf dem Desktop** an. Fenster schließen = Jarvis beendet sich.

## Lokal oder Claude

Im Zahnrad oben rechts wählst du **KI: Lokal (Ollama)** oder **Claude API** und das lokale Modell. Lokal ist gratis und offline, aber schwächer bei langen Browser-/PC-Aufgaben. Kann ein Modell keine Werkzeuge, chattet Jarvis damit einfach normal.

## Vollzugriff einrichten

- **Windows:** nichts zu tun.
- **macOS:** Beim ersten Mal fragt macOS nach Rechten. Erlaube unter *Systemeinstellungen → Datenschutz & Sicherheit* für **Terminal** (bzw. die App, aus der du startest): **Bedienungshilfen** (Maus/Tastatur) und **Bildschirmaufnahme** (Screenshots). Danach Jarvis neu starten.
- **Notbremse:** Maus schnell in eine Bildschirmecke ziehen → die laufende Maus-/Tastaturaktion bricht sofort ab. Oder „Jarvis, stopp“ / Esc / ■.

## Auto-Update

Jarvis prüft bei jedem Start, ob es auf GitHub eine neue Version gibt, und installiert sie selbst – egal ob per ZIP oder `git clone` installiert. Deine `.env`, dein Gedächtnis (`data/`) und `workspace/` bleiben dabei unangetastet. Abschalten: `JARVIS_AUTO_UPDATE=false` in der `.env`.

## Einstellungen (`.env`)

| Variable | Bedeutung |
|---|---|
| `ANTHROPIC_API_KEY` | dein Claude API-Key |
| `JARVIS_MODEL` | `claude-sonnet-5-5` (Standard) oder `claude-opus-5-5` |
| `JARVIS_USER_NAME` | wie Jarvis dich nennt |
| `JARVIS_CONFIRM_DANGEROUS` | `true` = Nachfrage vor Shell-Befehlen und Schreiben außerhalb des Workspace |
| `JARVIS_WEB_SEARCH` | Websuche über die Claude API an/aus |
| `JARVIS_COMPUTER_CONTROL` | `true` = Vollzugriff auf Maus, Tastatur, Bildschirm, Dateien, Prozesse |

Stimme, Tempo und Wake-Word stellst du im Zahnrad oben rechts ein.

## Sicherheit

- Shell-Befehle, Schreiben/Verschieben außerhalb von `workspace/`, Papierkorb und Programme beenden nur nach deinem **Ja**. Gelöscht wird nie endgültig, nur in den Papierkorb.
- Mails nur als **Entwurf**. Achtung: Unverlangte Werbe-Mails an Firmen sind in Österreich (TKG) und Deutschland (UWG) ohne vorherige Zustimmung verboten.
- Keine Passwörter, Zahlungen oder Käufe. Logins machst du selbst im Jarvis-Browserfenster – das Profil bleibt gespeichert.
- Die Oberfläche ist nur von deinem eigenen PC erreichbar (127.0.0.1).

## Ordner

```
main.py            Start
jarvis/agent.py    Gehirn (Claude + Werkzeuge)
jarvis/tools/      Browser, Google Maps, PC, Gedächtnis
web/               Oberfläche (Partikel-Orb, Sprache)
workspace/         Jarvis' Arbeitsordner, Websites unter workspace/sites/
data/              Gedächtnis, Browser-Profil
```

## Bekannte Grenzen

- Google Maps ändert gelegentlich sein Layout – dann liefert `maps_find_places` weniger Felder, bis es angepasst wird.
- Spracherkennung läuft über die Web Speech API von Chrome/Edge (braucht Internet). Firefox und Safari: nur Tippen.
