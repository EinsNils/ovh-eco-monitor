# OVH ECO Monitor

GitHub Actions prüft alle 20 Minuten KS-5, KS-5-B und RISE-1 mit 32 oder 64 GB RAM und ausschließlich SSD- oder NVMe-Laufwerken. Der Abgleich nutzt die ECO-Seite, den deutschen Bestellkatalog und die OVH-Verfügbarkeits-API. Ein API-Treffer garantiert keine Bestellung.

Die Standorte sind gra, eu-west-par-a, rbx, sbg, fra, waw und lon. Die Meldungen gehen an das Actions-Secret DISCORD_WEBHOOK. Die URL gehört ausschließlich in die Secret-Einstellungen.
Jeder Lauf sendet eine neue Discord-Nachricht mit Zeitstempel, auch bei unverändertem Bestand oder ohne Treffer. Bei positivem API-Bestand kontrolliert Playwright in Chrome die Optionen und den Bestellbutton. Keine Bestellung wird ausgelöst. Lokal mit installiertem Chrome nach pip install -r requirements.txt über python monitor.py --dry-run prüfen.

Das optionale Actions-Secret DISCORD_USER_ID enthält die numerische Benutzer-ID für persönliche Erwähnungen bei jeder Meldung. Gruppen- und Rollen-Pings sind deaktiviert.
