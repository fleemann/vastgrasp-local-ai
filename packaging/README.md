# Installer bauen und prüfen

Unter Linux öffnet der Menüeintrag das grafische Gerätefenster. Browseranmeldung, lokal gespeicherte Gerätekopplung und Lastschutz gehören zum normalen Start. Die native Windows- und macOS-Bedienung sowie die expliziten CLI-Modi behalten ihre bisherigen Einstiegspunkte.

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

Der MSI-Bau verwendet wixl und das [embeddable CPython 3.14.10 für x64](https://www.python.org/ftp/python/3.14.10/python-3.14.10-embed-amd64.zip). `python3 packaging/windows/build.py PYTHON_ZIP TESTAUSGABE.msi` prüft den fest hinterlegten SHA-256-Wert vor dem Entpacken und übernimmt auch die Python-Lizenz. Der Installer registriert den Client unter „Installierte Apps“ und legt einen Startmenüeintrag an. Installiert wird in „Programme“. Es gibt keine ausführbaren MSI-Custom-Actions. Ollama läuft als vom Nutzer gestarteter Dienst.

Die Testausgabe bleibt beim Release-Verantwortlichen. Auf dem Windows-Signierrechner signiert `packaging/windows/release.ps1 -InputMsi TESTAUSGABE.msi -Thumbprint ZERTIFIKAT -OutputDirectory FREIGABE` mit dem vorgesehenen Herausgeberzertifikat im Zertifikatspeicher. SignTool prüft die Authenticode-Kette und den Zeitstempel. Das Skript vergleicht den Signierer mit dem vorgegebenen Fingerabdruck. Vor dem Upload die freigegebene MSI auf einem frischen Windows-System installieren, starten und deinstallieren.

## macOS

Auf dem Mac mit Xcode-Werkzeugen führt `packaging/macos/release.sh FREIGABE` den PKG-Bau durch. Der Starter nutzt ein installiertes Python 3 und ein laufendes Ollama. Setze `TEAM_ID`, `INSTALLER_IDENTITY` und `NOTARY_PROFILE` auf die Kennungen des autorisierten Teams, des Developer-ID-Installer-Zertifikats und des Notarisierungsprofils im Schlüsselbund. Das Skript baut ein Paket ohne Installationsskripte, prüft die Herausgeberidentität und verlangt ein akzeptiertes Notarisierungsergebnis, ein gültiges angeheftetes Ticket und die Gatekeeper-Prüfung. Installationsziel ist `/Applications/VastGrasp`. Vor der Freigabe auf einem frischen Mac den Start, die Eingabeaufforderung und das Entfernen des installierten Ordners prüfen.
