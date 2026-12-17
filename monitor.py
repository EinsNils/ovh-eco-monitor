import json
import logging
import os
import re
import sys
from urllib.request import urlopen

DC = "gra eu-west-par-a rbx sbg fra waw lon".split()
SITE = "https://eco.ovhcloud.com/de/?display=list&localization=" + "%7C".join(DC)
API = "https://eu.api.ovh.com/v1/dedicated/server/datacenter/availabilities"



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


def discord(url, message):
    from urllib.request import Request
    if not re.fullmatch(r"https://discord[.]com/api/webhooks/[0-9]+/[A-Za-z0-9._-]+", url):
        raise ValueError("Discord-Webhook ungültig")
    body = {"content": message, "allowed_mentions":{"parse":[]}}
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


def product(code):
    return "https://eco.ovhcloud.com/de/kimsufi/" + MODELS[code].lower() + "/"


def direct(page, row, dc):
    page.set_default_timeout(12000)
    page.goto(product(row["planCode"]), wait_until="domcontentloaded", timeout=25000)
    site = page.get_by_role("button", name=dc+" button", exact=True)
    site.wait_for()
    page.wait_for_timeout(1200)
    if not site.is_enabled():
        return False
    site.evaluate("(el) => el.click()")
    page.get_by_role("heading", name="Storage", exact=True).first.wait_for()
    page.wait_for_timeout(800)
    ram = row["memory"].split("-")[1][:-1]
    disks = {"hardraid-3x960ssd":r"3\s*[x×]\s*960\s*GB",
             "softraid-2x1200nvme":r"2\s*[x×]\s*(?:1[,.]2\s*TB|1200\s*GB)",
             "softraid-2x450nvme":r"2\s*[x×]\s*450\s*GB"}
    patterns = [re.compile(r"^"+ram+r"\s*GB\b", re.I),
                re.compile("^"+disks[row["storage"]]+r".*(SSD|NVMe)", re.I)]
    radios = [page.get_by_role("radio", name=pat) for pat in patterns]
    for radio in radios:
        if radio.count() != 1 or not radio.is_enabled():
            return False
        if not radio.is_checked():
            card = page.get_by_role("button",name="bm-radio-card button",exact=True).filter(has=radio)
            card.evaluate("(el) => el.click()")
            page.wait_for_timeout(800)
    buy = page.get_by_role("button", name=re.compile(
        r"^(Bestellung fortsetzen|In den Warenkorb|Jetzt bestellen|Bestellen)( arrow-right)?$", re.I))
    callback = page.get_by_role("button",name=re.compile("zurückrufen lassen", re.I))
    return (site.is_enabled() and site.get_by_role("checkbox").is_checked()
            and all(r.is_checked() and r.is_enabled() for r in radios)
            and not callback.count() and buy.count() == 1 and buy.is_visible() and buy.is_enabled())


def report(rows, verify):
    offers, seen = [], set()
    for row in rows:
        code = row["planCode"]
        if code not in MODELS or not matches_hardware(row):
            continue
        for item in row["datacenters"]:
            dc = item["datacenter"]
            if dc not in DC:
                continue
            seen.add(code)
            logging.info("%s %s %s", row["fqn"], dc, item["availability"])
            if check([dict(row,datacenters=[item])],code) and verify(row,dc):
                ram = row["memory"].split("-")[1][:-1]
                offers.append(f"{MODELS[code]} · {dc} · {ram} GB RAM · {DISKS[row['storage']]}\n<{product(code)}>")
    if seen != set(MODELS):
        raise RuntimeError("Standortdaten fehlen")
    if offers:
        return "**OVH ECO · Bestellbutton aktiv**\n" + "\n".join(offers[:12])
    return "OVH ECO · KS-5 / KS-5-B · 32/64 GB RAM · SSD\nAktuell keine direkt kaufbaren Angebote gefunden."


def main():
    from playwright.sync_api import sync_playwright
    from contextlib import ExitStack
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    dry = "--dry-run" in sys.argv
    webhook = os.getenv("DISCORD_WEBHOOK")
    try:
        try:
            logging.info("ECO-Website: %s", catalog().keys() & MODELS.keys())
        except Exception:
            logging.warning("Modellliste nicht erreichbar")
        with urlopen(API, timeout=25) as response:
            rows = orderable(json.load(response), MODELS)
        with ExitStack() as stack:
            browser = None

            def verify(row, dc):
                nonlocal browser
                if browser is None:
                    pw = stack.enter_context(sync_playwright())
                    browser = pw.chromium.launch(channel="chrome")
                    stack.callback(browser.close)
                page = browser.new_page(locale="de-DE")
                try:
                    return direct(page, row, dc)
                finally:
                    page.close()

            message = report(rows, verify)
    except Exception:
        if not dry:
            discord(webhook, "OVH ECO · Prüfung unvollständig. Kaufbarkeit derzeit unklar.")
        raise
    logging.info("%s", message)
    if not dry:
        discord(webhook, message)


if __name__ == "__main__":
    main()
