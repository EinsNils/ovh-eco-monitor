import json
import logging
import os
import re
import sys
from pathlib import Path
from urllib.request import urlopen

DC = "gra eu-west-par-a rbx sbg fra waw lon".split()
SITE = "https://eco.ovhcloud.com/de/?display=list&localization=" + "%7C".join(DC)
API = "https://eu.api.ovh.com/v1/dedicated/server/datacenter/availabilities"
STATE = Path("state.json")


def catalog():
    with urlopen(SITE, timeout=20) as response:
        html = response.read().decode()
    names = {}
    for tile in html.split('data-product="true"')[1:]:
        name = re.search(r'data-product-id="([^"]+)', tile)
        if name:
            for code in re.findall(r'data-plancode="(?!default)([^"]+)"', tile):
                names[code] = name[1].split("-|-")[0]
    if not names:
        raise ValueError("Keine Produktcodes auf der ECO-Seite")
    return names


def matches_hardware(row):
    if not re.match(r"^ram-(32|64)g(?:-|$)", row["memory"]):
        return False
    drives = [row["storage"]]
    if row.get("systemStorage"):
        drives.append(row["systemStorage"])
    return all(re.fullmatch(r"(?:soft|hard)raid-\d+x\d+(?:ssd|nvme)(?:-system)?", d)
               for d in drives)


def orderable(rows, codes):
    url = "https://eu.api.ovh.com/v1/order/catalog/public/eco?ovhSubsidiary=DE"
    with urlopen(url, timeout=25) as response:
        plans = json.load(response)["plans"]
    choices = {plan["planCode"]: {f["name"]: set(f["addons"]) for f in plan["addonFamilies"]}
               for plan in plans if plan["planCode"] in codes}
    result = []
    for row in rows:
        code = row["planCode"]
        if code not in codes or not matches_hardware(row):
            continue
        if all(row[field]+"-"+code in choices[code][field] for field in ("memory","storage")):
            result.append(row)
        else:
            logging.info("Nicht im DE-Bestellkatalog: %s", row["fqn"])
    return result


def discord(url, title, locations, *, test=False):
    from urllib.request import Request
    if not re.fullmatch(r"https://discord[.]com/api/webhooks/[0-9]+/[A-Za-z0-9._-]+", url):
        raise ValueError("Discord-Webhook ungültig")
    heading = "Testmeldung · kein Bestandsalarm" if test else "Bestand gemeldet"
    body = {"content": "**OVH ECO · "+heading+"**\n"+title+"\n"+", ".join(locations)+"\n<"+SITE+">",
            "allowed_mentions":{"parse":[]}}
    req = Request(url+"?wait=true", data=json.dumps(body).encode(),
                  headers={"Content-Type":"application/json","User-Agent":"OVHMonitor/1.0"})
    try:
        with urlopen(req, timeout=20) as response:
            if not json.load(response).get("id"):
                raise ValueError()
    except Exception as exc:
        raise RuntimeError(f"Discord: {type(exc).__name__} {getattr(exc, 'code', 0)}") from None


def check(rows, code):
    found = set()
    seen = False
    unclear = False
    for row in rows:
        if row["planCode"] != code:
            continue
        for item in row["datacenters"]:
            dc, status = item["datacenter"], item["availability"]
            if dc in DC:
                seen = True
                if re.fullmatch(r"[1-9]\d*[HMD](?:-high|-low)?|available", status):
                    found.add(f"{dc} ({status})")
                elif status != "unavailable":
                    unclear = True
    if not seen:
        raise ValueError(f"{code}: keine passenden Standortdaten")
    return sorted(found) if found or not unclear else None


MODELS = {"24sk50-v1": "KS-5", "26sk50b-v1": "KS-5-B"}
DISKS = {"hardraid-3x960ssd": "3 × 960 GB SSD",
         "softraid-2x1200nvme": "2 × 1,2 TB NVMe SSD",
         "softraid-2x450nvme": "2 × 450 GB NVMe SSD"}


def process(rows, webhook, dry=False):
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    seen = set()
    for row in rows:
        code = row["planCode"]
        if code not in MODELS or not matches_hardware(row):
            continue
        ram = row["memory"].split("-")[1][:-1]
        disk = DISKS.get(row["storage"], row["storage"])
        for item in row["datacenters"]:
            dc = item["datacenter"]
            if dc not in DC:
                continue
            seen.add(code)
            key = row["fqn"] + "/" + dc
            status = check([dict(row, datacenters=[item])], code)
            logging.info("%s %s", key, item["availability"])
            if dry or status is None or bool(status) == state.get(key, False):
                continue
            if status:
                title = f"{MODELS[code]} | {ram} GB RAM | {disk}"
                discord(webhook, title, status)
            state[key] = bool(status)
            tmp = STATE.with_suffix(".tmp")
            tmp.write_text(json.dumps(state, sort_keys=True))
            tmp.replace(STATE)
    if seen != set(MODELS):
        raise RuntimeError(f"Fehlende Modelle: {set(MODELS) - seen}")


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.info("Prüfung gestartet")
    dry = "--dry-run" in sys.argv
    webhook = os.getenv("DISCORD_WEBHOOK")
    if not dry and not webhook:
        raise RuntimeError("DISCORD_WEBHOOK fehlt")
    if not dry and os.getenv("TEST_ALERT") == "true":
        discord(webhook, "GitHub Actions · KS-5 und KS-5-B", ["32/64 GB RAM · nur SSD"], test=True)
    try:
        names = catalog()
        logging.info("ECO-Website: %s", [names.get(code) for code in MODELS])
    except Exception as exc:
        logging.warning("ECO-Website nicht erreichbar: %s", exc)
    with urlopen(API, timeout=25) as response:
        rows = json.load(response)
    process(orderable(rows, MODELS), webhook, dry)


if __name__ == "__main__":
    main()
