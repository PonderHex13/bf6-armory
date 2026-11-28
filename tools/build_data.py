#!/usr/bin/env python3
"""Build data/weapons.json for BF6 Armory from two community sources.

Sources (both are fan sites; neither is official):
  * Battlefield Companion  https://www.companionbattlefield.com/weapons
      Derived from game files (Season 4 changelist). Used first for every stat
      it covers, but it is missing the newest weapons.
  * Battlefinity           https://battlefinity.gg/weapon-stats/battlefield
      Lists every weapon and has headshot multipliers, but some numbers are out of date.
      Used for weapons Companion lacks, for headshot multipliers, and as a fallback.

Usage:
  python3 tools/build_data.py --fetch      # download pages into .cache/, then build
  python3 tools/build_data.py              # rebuild from .cache/ only

Standard library only.
"""
import argparse
import datetime as dt
import html
import json
import os
import re
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.join(ROOT, ".cache")
OUT = os.path.join(ROOT, "data", "weapons.json")
PATCHES = os.path.join(ROOT, "data", "patches.json")
# Identify honestly; this runs only when someone starts it, a few dozen requests with a pause between each.
UA = "bf6-armory-data-builder/1.0 (fan stats page; +https://gitlab.com/ponderhex13/bf6-armory)"

COMP_BASE = "https://www.companionbattlefield.com"
BFIN_BASE = "https://battlefinity.gg"

CATEGORY_ORDER = ["Assault Rifle", "Carbine", "SMG", "LMG", "DMR", "Sniper Rifle", "Shotgun", "Pistol"]


# ---------------------------------------------------------------- fetching

def get(url):
    # Battlefinity answers some plain requests with markdown; a query string and
    # an explicit Accept header get the server-rendered HTML with embedded data.
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html,application/xhtml+xml"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", errors="replace")


def fetch_all(delay):
    os.makedirs(os.path.join(CACHE, "companion"), exist_ok=True)
    os.makedirs(os.path.join(CACHE, "battlefinity"), exist_ok=True)

    idx = get(f"{COMP_BASE}/weapons")
    slugs = sorted(set(re.findall(r'href="/weapons/([a-z0-9-]+)"', idx)))
    print(f"companion: {len(slugs)} weapons", file=sys.stderr)
    for s in slugs:
        open(os.path.join(CACHE, "companion", s + ".html"), "w").write(get(f"{COMP_BASE}/weapons/{s}"))
        time.sleep(delay)

    idx = get(f"{BFIN_BASE}/weapon-stats/battlefield?v=1")
    slugs = sorted(set(re.findall(r"/weapon/BF6/([a-z0-9-]+)", idx)))
    print(f"battlefinity: {len(slugs)} weapons", file=sys.stderr)
    for s in slugs:
        open(os.path.join(CACHE, "battlefinity", s + ".html"), "w").write(get(f"{BFIN_BASE}/weapon/BF6/{s}?v=1"))
        time.sleep(delay)


# ---------------------------------------------------------------- parsing

def parse_companion(path):
    t = open(path, encoding="utf-8").read()

    def g(pat):
        m = re.search(pat, t, re.S)
        return html.unescape(m.group(1).strip()) if m else None

    o = {"slug": os.path.basename(path)[:-5], "name": g(r'<h1 id="weapon-title">(.*?)</h1>')}
    for lab, val in re.findall(r'<div class="inspector-primary-metric">\s*<span>(.*?)</span>\s*<strong>(.*?)</strong>', t):
        o[lab] = val
    for lab, val in re.findall(r"<div><span>(.*?)</span><strong>(.*?)</strong></div>", t):
        o[lab] = val
    for lab, val in re.findall(r'<div class="inspector-detail-row">\s*<span>(.*?)</span>\s*<strong[^>]*>(.*?)</strong>', t):
        o[lab] = html.unescape(val)
    body = g(r'<h2 id="damage-title">.*?<tbody>(.*?)</tbody>') or ""
    o["ranges"] = [[html.unescape(c) for c in re.findall(r"<td>(.*?)</td>", r)]
                   for r in re.findall(r"<tr>(.*?)</tr>", body, re.S)]
    o["changelist"] = g(r'<h2 id="damage-title">.*?</div><span>(.*?)</span>')
    o["dateModified"] = g(r'"dateModified":"([^"]+)"')
    return o


def _match_brace(s, i):
    depth, in_str = 0, False
    for j in range(i, len(s)):
        c = s[j]
        if in_str:
            if c == '"' and s[j - 1] != "\\":
                in_str = False
            continue
        if c == '"':
            in_str = True
        elif c in "{[":
            depth += 1
        elif c in "}]":
            depth -= 1
            if depth == 0:
                return j + 1
    raise ValueError("unbalanced")


def _js_to_json(js):
    js = re.sub(r"\$R\[\d+\]=", "", js)
    js = js.replace("!1", "false").replace("!0", "true")
    js = re.sub(r"([{,])([A-Za-z_][A-Za-z0-9_]*):", r'\1"\2":', js)
    return json.loads(js)


def parse_battlefinity(path):
    """Return the Multiplayer ("BF6") stat record embedded in the page's router state."""
    t = open(path, encoding="utf-8", errors="replace").read()
    for m in re.finditer(r'\{game:"BF6",gun:', t):
        try:
            return _js_to_json(t[m.start():_match_brace(t, m.start())])
        except (ValueError, json.JSONDecodeError):
            continue
    return None


# ---------------------------------------------------------------- merging

def norm(s):
    return re.sub(r"[^a-z0-9]", "", s.lower()).replace("trait", "")


def num(s):
    m = re.search(r"-?\d+(\.\d+)?", (s or "").replace(",", ""))
    return float(m.group(0)) if m else None


def clean(v):
    if v is None:
        return None
    return int(v) if float(v).is_integer() else round(v, 3)


def companion_bands(rows):
    bands = []
    for rng, dmg, *_ in rows:
        a = re.match(r"(\d+)\s*[–-]\s*(\d+)", rng)
        b = re.match(r"(\d+)\+", rng)
        if a:
            bands.append({"from": int(a.group(1)), "to": int(a.group(2)), "dmg": clean(float(dmg))})
        elif b:
            bands.append({"from": int(b.group(1)), "to": None, "dmg": clean(float(dmg))})
    return bands


def battlefinity_bands(sd):
    pts = sorted((s for s in sd if "chest" in s), key=lambda s: s.get("dropoff", 0))
    return [{"from": s.get("dropoff", 0), "to": (pts[i + 1].get("dropoff", 0) if i + 1 < len(pts) else None),
             "dmg": clean(s["chest"]), "limb": clean(s.get("stomach", s["chest"])), "head": clean(s.get("head", s["chest"]))}
            for i, s in enumerate(pts)]


# Stomach/limb damage relative to chest since Update 1.3.3.0 (June 2026).
# Automatic weapons 0.84, DMRs 0.91, snipers 0.67; shotguns and sidearms unchanged.
LIMB_MULT = {"Sniper Rifle": 0.67, "DMR": 0.91, "Shotgun": 1.0, "Pistol": 1.0}

# Battlefinity's sniper bands predate 1.3.3.0 (0.8x limbs, old sweet spots), so
# snipers use Companion chest values plus the patch file's sweet spots instead.
BFIN_DAMAGE_STALE = {"Sniper Rifle"}
BFIN_SNAP = {10: 9, 20: 21, 35: 36}

# Companion's range tables show pre-1.3.3.0 chest damage. For automatic weapons
# 1.3.3.0 nudged these up (25 -> 26 etc.); this mapping is what every weapon present
# in both sources shows. Only used when the two sources' band shapes differ.
OLD_TO_NEW = {33.4: 35, 27.3: 27.5, 25: 26, 21.5: 21.6, 20: 20.6, 17.7: 17.8,
              16.7: 17.2, 15: 15, 14.3: 14.7, 12.5: 12.9}


# Headshot multiplier with STANDARD ammo (headshot ammo types raise it; we never assume them).
# Automatic weapons: x1.4 since 1.3.3.0 (was 1.34). DMRs and sidearms were not changed by
# 1.3.3.0; their standard values are from the community stats sheet (pre-1.3.3.0).
STANDARD_HS = {"Assault Rifle": 1.4, "Carbine": 1.4, "SMG": 1.4, "LMG": 1.4,
               "DMR": 1.34, "Pistol": 1.34, "Sniper Rifle": 1.75, "Shotgun": 1.0}
STANDARD_HS_BY_ID = {
    "svk-8-6": 1.5, "m39-emr": 1.5, "grt-cps": 1.5, "svdm": 1.5,  # 7.62 DMRs
    "m44": 1.5, "m357-trait": 1.5,                                  # revolvers
    "vz-61": 1.4,     # automatic sidearm, adjusted in 1.3.3.0 (rnkd.gg says 1.34)
    # Checked against rnkd.gg and Battlefinity (Nov 2026); used where they agree or a guide confirms:
    "mk-24": 1.57,    # 1.57 standard, 1.8 with Hollow Point (rnkd.gg, allthings.how; Battlefinity lists 1.8)
    "ef88": 1.34,     # rnkd.gg + Battlefinity
    "brod3": 1.34,    # rnkd.gg + Battlefinity
    "vssm": 1.8,      # rnkd.gg + Battlefinity
}
UNVERIFIED_HS = set()


def standard_hs(w):
    return STANDARD_HS_BY_ID.get(w["id"], STANDARD_HS.get(w["category"], 1.0))


def fill_zones(w):
    """Give every band limb damage (if missing) and head damage from the standard-ammo multiplier."""
    lm = LIMB_MULT.get(w["category"], 0.84)
    for b in w["damage"] or []:
        b.setdefault("limb", clean(round(b["dmg"] * lm, 2)))
        b["head"] = clean(round(b["dmg"] * w["hsMult"], 2))


SCALARS = [  # (our key, companion label, battlefinity key, conflict tolerance)
    ("rpm", "ROF (RPM)", "rpm", 1.5),
    ("velocity", "Bullet velocity", "bv", 5),
    ("mag", "MAG", "mag_size", 0),
    ("reload", "Reload", "reload", 0.15),
    ("ads", "ADS time", "ads", 10),
    ("hipfire", "Hipfire", "hipfire", None),
    ("precision", "Precision", "precision", None),
    ("control", "Control", "control", None),
    ("mobility", "Mobility", "mobility", None),
]


def build():
    comp = {}
    for f in sorted(os.listdir(os.path.join(CACHE, "companion"))):
        o = parse_companion(os.path.join(CACHE, "companion", f))
        if o["name"]:
            comp[norm(o["name"])] = o
    bfin = {}
    for f in sorted(os.listdir(os.path.join(CACHE, "battlefinity"))):
        o = parse_battlefinity(os.path.join(CACHE, "battlefinity", f))
        if o:
            o["slug"] = f[:-5]
            bfin[norm(o["gun"])] = o
        else:
            print(f"warn: no multiplayer data in battlefinity/{f}", file=sys.stderr)

    weapons = []
    for key in sorted(set(comp) | set(bfin)):
        c, b = comp.get(key), bfin.get(key)
        w = {
            "id": (c or {}).get("slug") or b["slug"],
            "name": c["name"] if c else b["gun"],
            "category": b["weapon_type"] if b else None,
        }
        if not w["category"]:
            w["category"] = {"AR": "Assault Rifle", "Sniper": "Sniper Rifle", "Sidearm": "Pistol"}.get(c["category"], c["category"])
        src, conflicts = {}, {}
        for k, cl, bk, tol in SCALARS:
            cv = num(c.get(cl)) if c else None
            bv = b.get(bk) if b else None
            if k == "control" and bv is not None and bv > 100:  # bad value in Battlefinity
                bv = None
            if cv is not None:
                w[k], src[k] = clean(cv), "companion"
                if tol is not None and bv is not None and abs(cv - bv) > tol:
                    conflicts[k] = clean(bv)
            elif bv is not None:
                w[k], src[k] = clean(bv), "battlefinity"
            else:
                w[k] = None
        w["hsMult"] = clean(b.get("hsmultiplier")) if b else None
        if c:
            w["recoilV"] = clean(num(c.get("Vertical recoil")))
            w["recoilH"] = clean(num(c.get("Horizontal recoil")))
            u = c.get("Unlock")
            w["unlock"] = None if u in (None, "Not documented") else u

        # Damage: Battlefinity first. It follows the 1.3.3.0 damage model (26 not 25,
        # separate limb/head values). Companion's range tables still show the old model.
        # Breakpoints: Companion (game files: 9/21/36/75 m). Battlefinity rounds them to 10/20/35.
        bands = []
        cb = companion_bands(c["ranges"]) if c else []
        bb = battlefinity_bands(b["simple_damage"]) if b and b.get("simple_damage") else []
        if w["category"] in BFIN_DAMAGE_STALE:
            bb = []
        if cb and bb and len(cb) == len(bb):
            # Same shape: Companion distances, Battlefinity (new-model) damage values.
            bands = [dict(x, **{"from": y["from"], "to": y["to"]}) for x, y in zip(bb, cb)]
            src["damage"] = "merged"
        elif cb:
            # Shapes differ: keep Companion's bands and lift old-model values to the new model.
            auto = bool(bb) and bb[0]["limb"] / bb[0]["dmg"] < 0.95
            bands = [dict(x, dmg=OLD_TO_NEW.get(x["dmg"], x["dmg"]) if auto else x["dmg"]) for x in cb]
            if bb:  # this weapon's own limb/head ratios from Battlefinity (e.g. vz. 61 is an automatic)
                lr, hr = bb[0]["limb"] / bb[0]["dmg"], bb[0]["head"] / bb[0]["dmg"]
                for x in bands:
                    x["limb"], x["head"] = clean(round(x["dmg"] * lr, 1)), clean(round(x["dmg"] * hr, 1))
            src["damage"] = "companion"
            if bb:
                print(f"note: {w['name']}: band shapes differ, using Companion bands"
                      f"{' (values converted)' if auto else ''}", file=sys.stderr)
        elif bb:
            # Battlefinity-only (newest weapons): undo its breakpoint rounding. Across every
            # weapon in both sources its 10/20/35 m are the game's 9/21/36 m.
            snap = lambda d: BFIN_SNAP.get(d, d)
            bands = [dict(x, **{"from": snap(x["from"]), "to": None if x["to"] is None else snap(x["to"])}) for x in bb]
            src["damage"] = "battlefinity"
        w["damage"] = bands or None
        w["source"] = "companion" if c else "battlefinity"
        w["fieldSource"] = src
        if conflicts:
            w["battlefinityDiffers"] = conflicts
        weapons.append(w)

    patches = json.load(open(PATCHES)) if os.path.exists(PATCHES) else {"patches": []}
    by_id = {w["id"]: w for w in weapons}
    new_ids = set(patches.get("newWeapons", {}).get("ids", []))
    for w in weapons:
        w.pop("newer", None)
        if w["id"] in new_ids:
            w["new"] = True
    for p in patches["patches"]:
        for wid, ch in p["changes"].items():
            w = by_id.get(wid)
            if not w:
                print(f"warn: patch '{p['name']}' names unknown weapon {wid}", file=sys.stderr)
                continue
            for k, v in ch.items():
                if k.startswith("_"):
                    continue
                w[k] = v
                w["fieldSource"][k] = "patch"
                w.get("battlefinityDiffers", {}).pop(k, None)
            if not w.get("battlefinityDiffers"):
                w.pop("battlefinityDiffers", None)
            w.setdefault("patched", []).append({"name": p["name"], "date": p["date"], "url": p["url"], "what": ch.get("_why")})
    for w in weapons:
        hs = standard_hs(w)
        if w.get("hsMult") is not None and abs(w["hsMult"] - hs) > 1e-6:
            w.setdefault("battlefinityDiffers", {})["hs"] = w["hsMult"]
        w["hsMult"] = hs
        w["fieldSource"]["hsMult"] = "standard ammo"
        if w["id"] in UNVERIFIED_HS:
            w["hsUnverified"] = True
        fill_zones(w)

    weapons.sort(key=lambda w: (CATEGORY_ORDER.index(w["category"]) if w["category"] in CATEGORY_ORDER else 99, w["name"].lower()))
    cl = next((c["changelist"] for c in comp.values() if c.get("changelist")), None)
    dm = next((c["dateModified"] for c in comp.values() if c.get("dateModified")), None)
    data = {
        "meta": {
            "generated": dt.date.today().isoformat(),
            "season": patches.get("season"),
            "patches": [{k: p[k] for k in ("name", "date", "url")} for p in patches["patches"]],
            "categories": CATEGORY_ORDER,
            "sources": [
                {"id": "companion", "name": "Battlefield Companion", "url": f"{COMP_BASE}/weapons",
                 "note": f"Game-file data, {cl or 'unknown changelist'}, last modified {dm or 'unknown'}"},
                {"id": "battlefinity", "name": "Battlefinity", "url": f"{BFIN_BASE}/weapon-stats/battlefield",
                 "note": "Used for weapons missing from Companion, headshot multipliers and gaps"},
            ],
        },
        "weapons": weapons,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w") as f:
        json.dump(data, f, indent=1, ensure_ascii=False)
        f.write("\n")
    n_bf = sum(1 for w in weapons if w["source"] == "battlefinity")
    n_p = sum(1 for w in weapons if w.get("patched"))
    print(f"wrote {OUT}: {len(weapons)} weapons ({n_bf} from Battlefinity only, {n_p} patched)", file=sys.stderr)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fetch", action="store_true", help="download fresh pages into .cache/ first")
    ap.add_argument("--delay", type=float, default=0.8, help="seconds between requests (default 0.8)")
    a = ap.parse_args()
    if a.fetch:
        fetch_all(a.delay)
    build()
