# Installer bauen und prüfen

Die Desktopstarter verwenden den Geräteclient aus diesem Repository. Sie fragen den Betriebsmodus bei jedem Start ab. Eine Neuinstallation startet keinen Hintergrunddienst und legt keinen Geräteschlüssel auf dem Datenträger ab.

## Linux

Auf einem Linux-x86-64-Baurechner mit Flatpak, GnuPG, AppStream Compose und OSTree führt `packaging/linux/build.sh AUSGABE` den signierten Paketbau durch. Setze `GNUPGHOME` auf den privaten Schlüsselbund und `SIGNING_FINGERPRINT` auf den vollständigen, unabhängig geprüften Fingerabdruck. Der Schlüssel muss im GPG-Agent für diesen Lauf entsperrt sein. Vor einem Folge-Release wird das bisherige OSTree-Repository nach `AUSGABE/repo` übernommen. So bleiben ältere Objekte für laufende Updates verfügbar. Sichere den verschlüsselten Schlüsselbund und das Widerrufszertifikat außerhalb des öffentlichen Repositorys.

Prüfe über eine separate Benutzerinstallation den Signaturnachweis mit `ostree --repo=PFAD_ZUM_BENUTZERREPO show --gpg-verify-remote=vastgrasp COMMIT`, den Desktopstart und die Kopplung. Veröffentlicht werden nur die signierten OSTree-Objekte, Referenzen und Repository-Metadaten im Branch `flatpak-stable` sowie die zugehörige `.flatpakref` auf vastgrasp.com. Der Client erhält Netzwerkzugriff. Die Berechnung übernimmt das lokal laufende Ollama.

## Windows x64

Der MSI-Bau verwendet wixl und das [embeddable CPython 3.14.10 für x64](https://www.python.org/ftp/python/3.14.10/python-3.14.10-embed-amd64.zip). `python3 packaging/windows/build.py PYTHON_ZIP TESTAUSGABE.msi` prüft den fest hinterlegten SHA-256-Wert vor dem Entpacken und übernimmt auch die Python-Lizenz. Der Installer registriert den Client unter „Installierte Apps“ und legt einen Startmenüeintrag an. Installiert wird in „Programme“. Es gibt keine ausführbaren MSI-Custom-Actions. Ollama läuft als vom Nutzer gestarteter Dienst.

Die Testausgabe bleibt beim Release-Verantwortlichen. Auf dem Windows-Signierrechner signiert `packaging/windows/release.ps1 -InputMsi TESTAUSGABE.msi -Thumbprint ZERTIFIKAT -OutputDirectory FREIGABE` mit dem vorgesehenen Herausgeberzertifikat im Zertifikatspeicher. SignTool prüft die Authenticode-Kette und den Zeitstempel. Das Skript vergleicht den Signierer mit dem vorgegebenen Fingerabdruck. Vor dem Upload die freigegebene MSI auf einem frischen Windows-System installieren, starten und deinstallieren.

## macOS

Auf dem Mac mit Xcode-Werkzeugen führt `packaging/macos/release.sh FREIGABE` den PKG-Bau durch. Der Starter nutzt ein installiertes Python 3 und ein laufendes Ollama. Setze `TEAM_ID`, `INSTALLER_IDENTITY` und `NOTARY_PROFILE` auf die Kennungen des autorisierten Teams, des Developer-ID-Installer-Zertifikats und des Notarisierungsprofils im Schlüsselbund. Das Skript baut ein Paket ohne Installationsskripte, prüft die Herausgeberidentität und verlangt ein akzeptiertes Notarisierungsergebnis, ein gültiges angeheftetes Ticket und die Gatekeeper-Prüfung. Installationsziel ist `/Applications/VastGrasp`. Vor der Freigabe auf einem frischen Mac den Start, die Eingabeaufforderung und das Entfernen des installierten Ordners prüfen.
