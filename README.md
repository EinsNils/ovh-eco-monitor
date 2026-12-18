# OVH ECO Monitor

GitHub Actions prüft alle 20 Minuten KS-5, KS-5-B und RISE-1 mit 32 oder 64 GB RAM und ausschließlich SSD- oder NVMe-Laufwerken. Der Abgleich nutzt die ECO-Seite, den deutschen Bestellkatalog und die OVH-Verfügbarkeits-API. Ein API-Treffer garantiert keine Bestellung.

Die Standorte sind gra, eu-west-par-a, rbx, sbg, fra, waw und lon. Die Meldungen gehen an das Actions-Secret DISCORD_WEBHOOK. Die URL gehört ausschließlich in die Secret-Einstellungen.
Jeder Lauf sendet eine neue Discord-Nachricht mit Zeitstempel, auch bei unverändertem Bestand oder ohne Treffer. Bei positivem API-Bestand kontrolliert Playwright in Chrome die Optionen und den Bestellbutton. Keine Bestellung wird ausgelöst. Lokal mit installiertem Chrome nach pip install -r requirements.txt über python monitor.py --dry-run prüfen.

Das optionale Actions-Secret DISCORD_USER_ID enthält die numerische Benutzer-ID für persönliche Erwähnungen bei jeder Meldung. Gruppen- und Rollen-Pings sind deaktiviert.

## Zeitsteuerung

OVH Timer wartet in der Umgebung ovh-20min jeweils 20 Minuten. Anschließend startet er einen neuen Timer und den Monitor über GitHubs kurzlebiges Workflow-Token. Die tatsächliche Startzeit hängt von der Runner-Warteschlange ab. Keine externen Token oder Zeitgeber erforderlich.

OVH Timer Recovery prüft bei einem stündlich geplanten Start, ob der Timer noch aktiv ist. Nur bei einem Ausfall startet er beide Workflows neu. Zum Pausieren zuerst OVH Timer Recovery deaktivieren, dann OVH Timer deaktivieren und den wartenden Lauf abbrechen. Zum Fortsetzen beide aktivieren und OVH Timer einmal manuell starten. OVH ECO ist unabhängig für einzelne Tests startbar.
