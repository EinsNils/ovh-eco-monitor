import time
from pathlib import Path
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


def discord(url, message, message_id=None):
    from urllib.request import Request
    if not re.fullmatch(r"https://discord[.]com/api/webhooks/[0-9]+/[A-Za-z0-9._-]+", url):
        raise ValueError("Discord-Webhook ungültig")
    body = {"content": message, "allowed_mentions":{"parse":[]}}
    if message_id is not None:
        if not re.fullmatch(r"[0-9]{17,20}", message_id):
            raise ValueError("Ungültige Status-ID")
        url += "/messages/" + message_id
    req = Request(url+"?wait=true", method="PATCH" if message_id is not None else "POST", data=json.dumps(body).encode(),
                  headers={"Content-Type":"application/json","User-Agent":"OVHMonitor/1.0"})
    try:
        with urlopen(req, timeout=20) as response:
            received = json.load(response).get("id")
            if not received or (message_id is not None and received != message_id):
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


MODELS = {"24sk50-v1": "KS-5", "26sk50b-v1": "KS-5-B", "24rise01-v2": "RISE-1"}
DISKS = {"hardraid-3x960ssd": "3 × 960 GB SSD",
         "softraid-2x1200nvme": "2 × 1,2 TB NVMe SSD",
         "softraid-2x450nvme": "2 × 450 GB NVMe SSD"}


def product(code):
    family = "rise" if code == "24rise01-v2" else "kimsufi"
    return f"https://eco.ovhcloud.com/de/{family}/{MODELS[code].lower()}/"


def disk_info(storage):
    count, gb, kind = re.fullmatch(r"(?:soft|hard)raid-(\d+)x(\d+)(ssd|nvme)", storage).groups()
    size = gb+r"\s*GB"
    if int(gb) >= 1000:
        tb = str(int(gb)/1000).rstrip("0").rstrip(".").replace(".", "[,.]")
        size = "(?:"+size+"|"+tb+r"\s*TB)"
    media = "NVMe" if kind == "nvme" else "SSD"
    return (DISKS.get(storage, f"{count} × {gb} GB {media}"),
            re.compile("^"+count+r"\s*[x×]\s*"+size+".*"+media, re.I))


def direct(page, row, dc):
    page.set_default_timeout(10000)
    site = page.get_by_role("button", name=dc+" button", exact=True)
    if page.url == "about:blank":
        page.goto(product(row["planCode"]), wait_until="domcontentloaded", timeout=25000)
        site.wait_for()
        page.wait_for_timeout(4500)
    box = site.get_by_role("checkbox")
    if not site.is_enabled():
        return False
    if not box.is_checked():
        box.evaluate("(el) => el.click()")
        page.wait_for_timeout(900)
    other = page.get_by_role("tabpanel").get_by_role("checkbox", checked=True)
    if other.count() > 1:
        for i in reversed(range(other.count())):
            if other.nth(i).evaluate("(el, target) => el !== target", box.element_handle()):
                other.nth(i).evaluate("(el) => el.click()")
                page.wait_for_timeout(750)
    if not box.is_checked() or other.count() != 1:
        return False
    ram = row["memory"].split("-")[1][:-1]
    patterns = [re.compile(r"^"+ram+r"\s*GB\b", re.I),
                disk_info(row["storage"])[1]]
    radios = [page.get_by_role("radio", name=pat) for pat in patterns]
    for radio in radios:
        if radio.count() != 1 or not radio.is_enabled():
            return False
        if not radio.is_checked():
            card = page.get_by_role("button", name="bm-radio-card button", exact=True).filter(has=radio)
            (card if card.count() == 1 else radio).evaluate("(el) => el.click()")
            page.wait_for_timeout(800)
    buy = page.get_by_role("button", name=re.compile(
        r"^(Bestellung fortsetzen|In den Warenkorb|Jetzt bestellen|Bestellen)( arrow-right)?$", re.I))
    callback = page.get_by_role("button",name=re.compile("zurückrufen lassen", re.I))
    return (other.count() == 1 and site.is_enabled() and site.get_by_role("checkbox").is_checked()
            and all(r.is_checked() and r.is_enabled() for r in radios)
            and not callback.count() and buy.count() == 1 and buy.is_visible() and buy.is_enabled())


def report(rows, verify):
    offers, seen, absent = {}, set(), set()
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
            key = row["fqn"] + "/" + dc
            status = check([dict(row,datacenters=[item])],code)
            if status is None:
                continue
            verified = verify(row, dc) if status else False
            if verified is None:
                continue
            if verified:
                ram = row["memory"].split("-")[1][:-1]
                place = {"fra":"Limburg", "waw":"Warschau", "lon":"Erith", "gra":"Gravelines", "rbx":"Roubaix", "sbg":"Straßburg"}.get(dc, dc)
                offers[key] = f"{MODELS[code]} · {place} · {ram} GB RAM · {disk_info(row['storage'])[0]}\n<{product(code)}>"
            else:
                absent.add(key)
    if seen != set(MODELS):
        raise RuntimeError("Standortdaten fehlen")
    return offers, absent


def update(webhook, text):
    stamp = f"Letzte Prüfung <t:{int(time.time())}:F>"
    discord(webhook, text+"\n"+stamp, os.environ["DISCORD_STATUS_ID"])
    logging.info("Statusmeldung aktualisiert")


def summary(values):
    groups = {}
    for value in values:
        line, _, url = value.partition("\n")
        model, _, detail = line.partition(" · ")
        groups.setdefault((model,url), []).append(detail)
    return "\n".join(f"**{model}** {url}\n" + "\n".join(details)
                     for (model,url), details in groups.items())


def publish(webhook, offers, absent, state=Path("state.json")):
    previous = set(json.loads(state.read_text())) if state.exists() else set()
    active = previous - absent
    fresh = sorted(offers.keys() - previous)
    if offers:
        text = f"**OVH ECO · {len(offers)} direkt kaufbare Konfigurationen**\n"
        text += summary(list(offers.values())[:30])
    else:
        text = "OVH ECO · KS-5 / KS-5-B / RISE-1 · 32/64 GB RAM · SSD\nAktuell keine direkt kaufbaren Angebote gefunden."
    update(webhook, text)
    for i in range(0, len(fresh), 30):
        batch = fresh[i:i+30]
        discord(webhook, "**OVH ECO · Jetzt bestellbar**\n"+summary(offers[k] for k in batch))
        active.update(batch)
        state.write_text(json.dumps(sorted(active)))
    if not fresh and (active != previous or not state.exists()):
        state.write_text(json.dumps(sorted(active)))
    logging.info("Neue Angebote: %d", len(fresh))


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
            pages = {}

            def verify(row, dc):
                nonlocal browser
                if browser is None:
                    pw = stack.enter_context(sync_playwright())
                    browser = pw.chromium.launch(channel="chrome")
                    stack.callback(browser.close)
                key = (row["planCode"], dc)
                if key not in pages:
                    pages[key] = browser.new_page(locale="de-DE")
                page = pages[key]
                try:
                    result = direct(page, row, dc)
                    logging.info("Bestellbutton %s %s: %s", row["fqn"], dc, result)
                    return result
                except Exception:
                    logging.exception("Unklare Prüfung %s", key)
                    pages.pop(key).close()
                    return None

            offers, absent = report(rows, verify)
    except Exception:
        if not dry:
            update(webhook, "OVH ECO · Prüfung unvollständig. Kaufbarkeit derzeit unklar.")
        raise
    logging.info("Bestellbar: %d", len(offers))
    if not dry:
        publish(webhook, offers, absent)


if __name__ == "__main__":
    main()
