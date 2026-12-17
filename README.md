# OVH ECO Monitor

GitHub Actions prüft alle fünf Minuten KS-5 und KS-5-B mit 32 oder 64 GB RAM und ausschließlich SSD- oder NVMe-Laufwerken. Der Abgleich nutzt die ECO-Seite, den deutschen Bestellkatalog und die OVH-Verfügbarkeits-API. Ein API-Treffer garantiert keine Bestellung.

Die Standorte sind gra, eu-west-par-a, rbx, sbg, fra, waw und lon. Die Meldungen gehen an das Actions-Secret DISCORD_WEBHOOK. Die URL gehört ausschließlich in die Secret-Einstellungen.

Der Branch ovh-state speichert nur den letzten bekannten Alarmstatus pro Ausstattung und Standort. Unklare Antworten setzen keinen Alarm zurück. Für den manuellen Versand einer Testnachricht im Actions-Tab den Workflow mit test_alert starten.

Für lokale Prüfungen ohne Discord genügen Python 3.12, python -m unittest und python monitor.py --dry-run. GitHub kann geplante Läufe verzögern oder auslassen.
