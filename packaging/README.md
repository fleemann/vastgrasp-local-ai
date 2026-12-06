# Installer bauen und prüfen

Unter Linux öffnet der Menüeintrag das grafische Gerätefenster. Browseranmeldung, lokal gespeicherte Gerätekopplung und Lastschutz gehören zum normalen Start. Unter Linux ist das ein eigenes GTK-4-Fenster (`linux_window.py`, braucht `gir1.2-webkit-6.0`, also Ubuntu 24.04 oder neuer; ohne das Paket öffnet sich die Seite im Standardbrowser). Der Windows-Starter öffnet das Gerätefenster als eigenes Programm (`VastGrasp.exe`, gebaut mit `packaging/windows/window.ps1`), der macOS-Starter im Standardbrowser. Dort sind Verbinden, Trennen, Pause, Beenden und die Schalter für Ressourcen, Modelle und Workflows verfügbar. Unter Windows kommt der Autostart dazu; der Client läuft dort ohne offenen Tab weiter.

## Linux

Auf einem Linux-x86-64-Baurechner mit Flatpak, GnuPG, AppStream Compose und OSTree führt `packaging/linux/build.sh AUSGABE` den signierten Paketbau durch. Setze `GNUPGHOME` auf den privaten Schlüsselbund und `SIGNING_FINGERPRINT` auf den vollständigen, unabhängig geprüften Fingerabdruck. Der Schlüssel muss im GPG-Agent für diesen Lauf entsperrt sein. Vor einem Folge-Release wird das bisherige OSTree-Repository nach `AUSGABE/repo` übernommen. So bleiben ältere Objekte für laufende Updates verfügbar. Sichere den verschlüsselten Schlüsselbund und das Widerrufszertifikat außerhalb des öffentlichen Repositorys.

Prüfe über eine separate Benutzerinstallation den Signaturnachweis mit `ostree --repo=PFAD_ZUM_BENUTZERREPO show --gpg-verify-remote=vastgrasp COMMIT`, den Desktopstart und die Kopplung. Veröffentlicht werden nur die signierten OSTree-Objekte, Referenzen und Repository-Metadaten im Branch `flatpak-stable` sowie die zugehörige `.flatpakref` auf vastgrasp.com. Der Client erhält Netzwerk- und Displayzugriff, GPU-Gerätezugriff für NVML sowie Lesezugriff auf /sys/fs/cgroup. CPU-Szenen berechnet der mitgelieferte Software-Encoder. Text- und modellgestützte Medienaufträge verwenden die lokalen Ollama- und ComfyUI-Dienste.

Das veröffentlichte [Ubuntu-Paket](https://raw.githubusercontent.com/fleemann/vastgrasp-local-ai/flatpak-stable/packages/vastgrasp-local-ai_1.3.0_all.deb) trägt eine [abgetrennte Paketsignatur](https://raw.githubusercontent.com/fleemann/vastgrasp-local-ai/flatpak-stable/packages/vastgrasp-local-ai_1.3.0_all.deb.asc). Zum Prüfen importiere `packaging/linux/release-key.asc` in einen separaten Schlüsselbund, gleiche den Fingerabdruck mit dem Installer ab und prüfe `gpg --verify vastgrasp-local-ai_1.3.0_all.deb.asc vastgrasp-local-ai_1.3.0_all.deb`.

## Ubuntu-Paket lokal installieren und testen

```sh
packaging/linux/build-deb.sh /tmp/vastgrasp-local-ai.deb
sudo apt install /tmp/vastgrasp-local-ai.deb
vastgrasp --check
```

Das Debian-Paket enthält den gleichen Python-Client wie Flatpak, MSI und PKG sowie einen Starter im Anwendungsmenü. Für zwei getrennte Geräte wird dasselbe Paket in beiden Ubuntu-Installationen installiert. Jedes Gerät verwendet seinen eigenen gekoppelten Schlüssel. Für einen einzelnen Übergabetest:

```sh
vastgrasp --own --once --secret-file /run/secrets/device-token
```

`tests/ubuntu.sh` baut das Paket und installiert es in Ubuntu 24.04. Die Tests starten den installierten Client als unprivilegierten Benutzer ohne externes Netzwerk mit lokalen API- und Ollama-Testdiensten. Sie prüfen Profilerkennung, Desktop-Einstieg, eigenen Compute-Auftrag, Entwurfsverdienst, Heartbeat, Abgabe und Wiederholung nach Verbindungsabbruch. Das Testimage `vastgrasp-device:ubuntu-test` steht anschließend für weitere Läufe bereit. Auf einem Linux-Docker-Host mit lokalen Modelldiensten zeigt folgender Aufruf deren Profile an:

```sh
docker run --rm --network host vastgrasp-device:ubuntu-test vastgrasp --check
```

Im isolierten Testbetrieb ersetzt `--local-api http://127.0.0.1:PORT` die Plattform durch den Loopback-Testdienst. Dessen lokaler Speicheradapter stellt signierte Einzelobjekte unter demselben Ursprung bereit. Für die reguläre Kopplung gelten die eingebauten Pilot- und Staging-Adressen.

## Windows x64

Das MSI enthält das eingebettete CPython 3.14.10 und FFmpeg 9.1 mit libx264. Lade das offizielle Windows-x64-Python-ZIP und das [FFmpeg-Release-ZIP `ffmpeg-9.1-essentials_build.zip`](https://github.com/GyanD/codexffmpeg/releases/download/9.1/ffmpeg-9.1-essentials_build.zip) in denselben Buildordner. `python packaging/windows/build.py PYTHON_ZIP AUSGABE.msi` prüft die SHA-256-Werte der Archive und des entpackten Encoders. Auf Linux verwendet der Bau wixl, auf Windows unterstützt er WiX 3 mit Candle und Light. Der Startmenüeintrag öffnet den installierten Client. Nach einer Installation mit Oberfläche (Doppelklick oder `/qb`) startet das MSI den Client selbst, stille Installationen mit `/qn` bleiben ohne Start. `device_setup.py` übernimmt danach die hardwareabhängige Einrichtung. Eine Deinstallation widerruft das Gerät auf der Plattform und entfernt Kopplung, Autostart, Einstellungen und `%LOCALAPPDATA%\VastGrasp` des deinstallierenden Benutzers; ein Upgrade behält sie. [Python-Laufzeit](https://www.python.org/ftp/python/3.14.10/python-3.14.10-embed-amd64.zip) · [Encoder und Quellennachweis](windows/FFmpeg-SOURCES.txt)

Auf einer frischen Windows-x64-Testmaschine führt `tests/windows-installer.ps1` Paketbau, Installation, Renderauftrag, Kopplung und Deinstallation aus. Für die Veröffentlichung signiert `packaging/windows/release.ps1 -InputMsi AUSGABE.msi -Thumbprint ZERTIFIKAT -OutputDirectory FREIGABE` das Paket über das vorgesehene Herausgeberzertifikat. SignTool prüft Authenticode, Fingerabdruck und Zeitstempel.

## macOS

Baue das Paket getrennt auf Apple Silicon und Intel. `packaging/macos/build-qa.sh AUSGABE` erstellt das interne Testpaket mit einer passenden Python-Laufzeit und FFmpeg. `sh tests/macos-installer.sh` baut und installiert es auf einem frischen Test-Mac. Der Test prüft den App-Starter, die CPU- und Speichergrenzen, die Kodierung und den Weg eines Abschnitts vom Auftrag bis zur Abgabe.

Für ein Release ruft der Signierrechner `packaging/macos/release.sh AUSGABE` mit `TEAM_ID`, `APPLICATION_IDENTITY`, `INSTALLER_IDENTITY` und einem eingerichteten `NOTARY_PROFILE` auf. Der Bau signiert die eingebetteten Programme, die App und das Paket. Das veröffentlichbare PKG entsteht nach erfolgreicher Apple-Notarisierung und Gatekeeper-Prüfung.
