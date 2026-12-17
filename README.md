# OVH ECO Monitor

GitHub Actions prüft alle fünf Minuten KS-5, KS-5-B und RISE-1 mit 32 oder 64 GB RAM und ausschließlich SSD- oder NVMe-Laufwerken. Der Abgleich nutzt die ECO-Seite, den deutschen Bestellkatalog und die OVH-Verfügbarkeits-API. Ein API-Treffer garantiert keine Bestellung.

Die Standorte sind gra, eu-west-par-a, rbx, sbg, fra, waw und lon. Die Meldungen gehen an das Actions-Secret DISCORD_WEBHOOK. Die URL gehört ausschließlich in die Secret-Einstellungen.
Jeder Lauf bearbeitet die vorhandene Statusmeldung über das Secret DISCORD_STATUS_ID. Nur neue oder erneut bestellbare Angebote lösen separate Meldungen aus. Der Branch ovh-state enthält dafür die zuletzt gemeldeten Konfigurationen. Bei positivem API-Bestand kontrolliert Playwright in Chrome die Optionen und den Bestellbutton. Keine Bestellung wird ausgelöst. Lokal mit installiertem Chrome nach pip install -r requirements.txt über python monitor.py --dry-run prüfen.

