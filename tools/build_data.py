#!/usr/bin/env python3
"""Build data/weapons.json for BF6 Armory by cross-checking several community sources.

Every value on the page records which sources agree with it. No single site's data is
taken wholesale: a value is "confirmed" when two or more independent sources agree.

Primary source (the starting value for each stat):
  * BF6 Tracker            https://battlefield6tracker.com/weapons/
      Game data ("Data version" on each page), all weapons, damage ramps, limb and
      headshot multipliers. Its terms allow light programmatic access.
Check sources (each agreeing value counts as one more confirmation):
  * Battlefield Companion  https://www.companionbattlefield.com/weapons   (game files)
  * Battlefinity           https://battlefinity.gg/weapon-stats/battlefield
  * Community database     https://bf6-weapon-stats.vercel.app/        (firing-range measurements)
  * rnkd.gg                https://rnkd.gg/battlefield6/weapons/
  * EA patch notes         data/patches.json
  * Player tests           PLAYER_TESTS below

Usage:
  python3 tools/build_data.py --fetch      # download pages into .cache/, then build
  python3 tools/build_data.py              # rebuild from .cache/ only

Standard library only.
"""
import argparse
import datetime as dt
import html
import json
import math
import os
import re
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.join(ROOT, ".cache")
OUT = os.path.join(ROOT, "data", "weapons.json")
PATCHES = os.path.join(ROOT, "data", "patches.json")
# Identify honestly; this runs only when someone starts it, with a pause between requests.
UA = "bf6-armory-data-builder/1.0 (fan stats page; +https://github.com/PonderHex13/bf6-armory)"

BT_BASE = "https://battlefield6tracker.com"
COMP_BASE = "https://www.companionbattlefield.com"
BFIN_BASE = "https://battlefinity.gg"
COMMUNITY_URL = "https://bf6-weapon-stats.vercel.app/"
RNKD_BASE = "https://rnkd.gg/battlefield6/weapons"

CATEGORY_ORDER = ["Assault Rifle", "Carbine", "SMG", "LMG", "DMR", "Sniper Rifle", "Shotgun", "Pistol"]
SOURCE_INFO = {
    "bf6tracker": ("BF6 Tracker", f"{BT_BASE}/weapons/"),
    "companion": ("Battlefield Companion", f"{COMP_BASE}/weapons"),
    "battlefinity": ("Battlefinity", f"{BFIN_BASE}/weapon-stats/battlefield"),
    "community": ("Community database", COMMUNITY_URL),
    "rnkd": ("rnkd.gg", f"{RNKD_BASE}/"),
    "patch": ("EA patch notes", "https://www.ea.com/games/battlefield/battlefield-6/news"),
    "player": ("Player test", None),
}
# When sources disagree, the value with most supporters wins; ties go to the earlier source.
PRIORITY = ["player", "patch", "bf6tracker", "companion", "rnkd", "battlefinity", "community"]

# Weapons in the game data that aren't regular multiplayer guns (yet).
EXCLUDE = {"MP-RMG", "Rorsch Mk-2 SMRW", "DS-23 Pulse Rifle",   # battle pickups
           "Mk 1 Mod 0"}                                         # unreleased (Season 5 phase 3)

# Stomach/limb damage relative to chest, by class, from EA's Update 1.3.3.0 notes
# (automatics 0.84, DMRs 0.91, snipers 0.67; shotguns and sidearms unchanged).
LIMB_BY_CLASS = {"Assault Rifle": 0.84, "Carbine": 0.84, "SMG": 0.84, "LMG": 0.84,
                 "DMR": 0.91, "Sniper Rifle": 0.67, "Shotgun": 1.0, "Pistol": 1.0}
# Weapons whose limb multiplier a later patch changed without giving a number (1.4.2.0: VSSM).
LIMB_CLASS_EXCEPTIONS = {"vssm"}

# Values confirmed by the project owner in game.
PLAYER_TESTS = {
    "mk24": {"hsMult": 1.57},  # standard ammo; 1.8 with Hollow Point
}


# ---------------------------------------------------------------- fetching

def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html,application/xhtml+xml"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", errors="replace")


def _save(folder, name, text):
    os.makedirs(os.path.join(CACHE, folder), exist_ok=True)
    with open(os.path.join(CACHE, folder, name), "w") as f:
        f.write(text)


def fetch_all(delay):
    # BF6 Tracker: their terms allow programs within rate limits; keep it gentle.
    slugs = sorted(set(re.findall(r'href="/weapons/([a-z0-9]+)"', get(f"{BT_BASE}/weapons/"))))
    print(f"bf6tracker: {len(slugs)} weapons", file=sys.stderr)
    for s in slugs:
        _save("bf6tracker", s + ".html", get(f"{BT_BASE}/weapons/{s}/"))
        time.sleep(max(delay, 1.5))

    slugs = sorted(set(re.findall(r'href="/weapons/([a-z0-9-]+)"', get(f"{COMP_BASE}/weapons"))))
    print(f"companion: {len(slugs)} weapons", file=sys.stderr)
    for s in slugs:
        _save("companion", s + ".html", get(f"{COMP_BASE}/weapons/{s}"))
        time.sleep(delay)

    # Battlefinity answers some requests with markdown; a query string gets the HTML.
    slugs = sorted(set(re.findall(r"/weapon/BF6/([a-z0-9-]+)", get(f"{BFIN_BASE}/weapon-stats/battlefield?v=1"))))
    print(f"battlefinity: {len(slugs)} weapons", file=sys.stderr)
    for s in slugs:
        _save("battlefinity", s + ".html", get(f"{BFIN_BASE}/weapon/BF6/{s}?v=1"))
        time.sleep(delay)

    _save("community", "index.html", get(COMMUNITY_URL))

    slugs = sorted(set(re.findall(r'href="/battlefield6/weapons/([a-z0-9-]+)/?"', get(f"{RNKD_BASE}/"))))
    print(f"rnkd: {len(slugs)} weapons", file=sys.stderr)
    for s in slugs:
        _save("rnkd", s + ".html", get(f"{RNKD_BASE}/{s}/"))
        time.sleep(delay)


# ---------------------------------------------------------------- helpers

def norm(s):
    return re.sub(r"[^a-z0-9]", "", (s or "").lower()).replace("trait", "")


def num(s):
    m = re.search(r"-?\d+(\.\d+)?", str(s or "").replace(",", ""))
    return float(m.group(0)) if m else None


def clean(v):
    if v is None:
        return None
    return int(v) if float(v).is_integer() else round(float(v), 3)


def text_of(page):
    page = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", page, flags=re.S)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", page)))


def _cells(fragment):
    return [html.unescape(re.sub(r"<[^>]+>", "", c)).strip() for c in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", fragment, re.S)]


def stk(d):
    return math.ceil(100 / d - 1e-6)


# ---------------------------------------------------------------- parsers

def parse_bf6tracker(path):
    """Base stats and the damage table (with linear ramps) from a BF6 Tracker weapon page."""
    t = open(path, encoding="utf-8", errors="replace").read()
    h1 = re.search(r"<h1>(.*?)</h1>", t)
    if not h1:
        return None
    o = {"slug": os.path.basename(path)[:-5], "name": html.unescape(h1.group(1)).strip()}
    ver = re.search(r"Data version (\d{4}-\d{2}-\d{2})", t)
    o["version"] = ver.group(1) if ver else None
    base = re.search(r"<h2>Base stats</h2><table>(.*?)</table>", t, re.S)
    for row in re.findall(r"<tr>(.*?)</tr>", base.group(1) if base else "", re.S):
        c = _cells(row)
        if len(c) == 2:
            o[c[0]] = c[1]
    dmg = re.search(r"<h2>Damage and time to kill</h2><table>.*?<tbody>(.*?)</tbody>", t, re.S)
    rows = [_cells(r) for r in re.findall(r"<tr>(.*?)</tr>", dmg.group(1) if dmg else "", re.S)]
    bands = []
    for rng, d, *_ in rows:
        m = re.match(r"([\d.]+)\s*[–-]\s*([\d.]+)\s*m", rng) or re.match(r"([\d.]+)\s*m\+", rng)
        if not m:
            continue
        lo = float(m.group(1))
        hi = float(m.group(2)) if m.lastindex == 2 else None
        bands.append({"from": lo, "to": hi, "vals": [float(x) for x in re.findall(r"[\d.]+", d)]})
    # Ramps are written high-low ("100-80") whichever way they run: pick the end that
    # continues from the previous band.
    out, prev_end = [], None
    for b in bands:
        rng = {"from": clean(b["from"]), "to": clean(b["to"]) if b["to"] is not None else None}
        if len(b["vals"]) == 2:
            hi_v, lo_v = max(b["vals"]), min(b["vals"])
            start = hi_v if prev_end is None else (lo_v if abs(lo_v - prev_end) <= abs(hi_v - prev_end) else hi_v)
            end = lo_v if start == hi_v else hi_v
            out.append({**rng, "dmg": clean(start), "dmgEnd": clean(end)})
            prev_end = end
        elif b["vals"]:
            out.append({**rng, "dmg": clean(b["vals"][0])})
            prev_end = b["vals"][0]
    o["bands"] = out
    return o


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
    o["bands"] = []
    for r in re.findall(r"<tr>(.*?)</tr>", body, re.S):
        c = [html.unescape(x) for x in re.findall(r"<td>(.*?)</td>", r)]
        a = re.match(r"(\d+)\s*[–-]\s*(\d+)", c[0]) if c else None
        b = re.match(r"(\d+)\+", c[0]) if c else None
        if a or b:
            o["bands"].append({"from": int((a or b).group(1)), "to": int(a.group(2)) if a else None, "dmg": float(c[1])})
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


def parse_battlefinity(path):
    """The multiplayer ("BF6") stat record embedded in the page's router state."""
    t = open(path, encoding="utf-8", errors="replace").read()
    for m in re.finditer(r'\{game:"BF6",gun:', t):
        try:
            js = t[m.start():_match_brace(t, m.start())]
            js = re.sub(r"\$R\[\d+\]=", "", js).replace("!1", "false").replace("!0", "true")
            o = json.loads(re.sub(r"([{,])([A-Za-z_][A-Za-z0-9_]*):", r'\1"\2":', js))
        except (ValueError, json.JSONDecodeError):
            continue
        pts = sorted((s for s in o.get("simple_damage") or [] if "chest" in s), key=lambda s: s.get("dropoff", 0))
        o["bands"] = [{"from": s.get("dropoff", 0), "dmg": s["chest"]} for s in pts]
        return o
    return None


def parse_community(path):
    """Weapons array from the community database's server-rendered page (firing-range measurements)."""
    t = open(path, encoding="utf-8").read()
    s = "".join(json.loads('"' + c + '"') for c in re.findall(r'self\.__next_f\.push\(\[1,"(.*?)"\]\)', t, re.S))
    i = s.find('"weapons":[')
    if i < 0:
        return {}
    j = i + len('"weapons":')
    out = {}
    for w in json.loads(s[j:_match_brace(s, j)]):
        out[norm(w["name"])] = {"name": w["name"], "rpm": w.get("fireRate"), "mag": w.get("magazine"),
                                "samples": sorted((d["distance"], d["damage"]) for d in w.get("damages", []))}
    return out


def parse_rnkd(path):
    s = text_of(open(path, encoding="utf-8", errors="replace").read())
    name = re.search(r"Battle Hub (.*?) (?:Assault Rifle|Carbine|SMG|LMG|DMR|Sniper Rifle|Shotgun|Pistol|Sidearm|Handgun)", s)
    g = lambda pat: (lambda m: float(m.group(1)) if m else None)(re.search(pat, s))
    return {"name": name.group(1) if name else None, "damage": g(r"Damage: ([\d.]+)"),
            "rpm": g(r"Fire Rate: ([\d.]+) RPM"), "velocity": g(r"Muzzle Velocity: ([\d.]+) m/s"),
            "mag": g(r"Mag Size: ([\d.]+)"), "reload": g(r"Reload Time: ([\d.]+) s"),
            "ads": g(r"Aim Downsight Speed: ([\d.]+) ms"), "hsMult": g(r"Headshot Multiplier: ([\d.]+)")}


def load(folder, parser, key):
    out = {}
    d = os.path.join(CACHE, folder)
    for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        o = parser(os.path.join(d, f))
        if o and key(o):
            out[norm(key(o))] = o
    return out


# ---------------------------------------------------------------- cross-checking

TOL = {"rpm": 1.5, "velocity": 5, "mag": 0, "reload": 0.06, "ads": 10, "hsMult": 0.02, "limbMult": 0.02,
       "hipfire": 1, "precision": 1, "control": 1, "mobility": 1}


def pick(cands, tol):
    """cands: {source: value}. Returns (value, [agreeing sources], {disagreeing source: value})."""
    cands = {k: v for k, v in cands.items() if v is not None}
    if not cands:
        return None, [], {}
    best = None
    for src in sorted(cands, key=PRIORITY.index):
        group = [s for s, v in cands.items() if abs(v - cands[src]) <= tol + 1e-9]
        if best is None or len(group) > len(best[1]):
            best = (cands[src], group)
    val, group = best
    group = sorted(group, key=PRIORITY.index)
    return clean(val), group, {s: clean(v) for s, v in cands.items() if s not in group}


def dmg_at(bands, d):
    """Chest damage at distance d, interpolating ramps."""
    for b in bands:
        if d >= b["from"] and (b["to"] is None or d < b["to"]):
            if b.get("dmgEnd") is not None and b["to"] is not None:
                return b["dmg"] + (b["dmgEnd"] - b["dmg"]) * (d - b["from"]) / (b["to"] - b["from"])
            return b["dmg"]
    return None


def band_support(w, b, i, src):
    """Which check sources agree with band b (index i) of weapon w."""
    sup, notes = ["bf6tracker"], []
    lo, hi = b["from"], b["to"] if b["to"] is not None else 1e9
    ramp = b.get("dmgEnd") is not None
    # Companion: a band starting within 1.5 m with the same shots to kill (its table rounds to kill thresholds)
    c = src.get("companion")
    if c and c["bands"] and not ramp:
        hit = [x for x in c["bands"] if abs(x["from"] - lo) <= 1.5]
        if hit and stk(hit[0]["dmg"]) == stk(b["dmg"]):
            sup.append("companion")
    # Battlefinity: its band covering the start of ours has the same value (it rounds distances).
    # For ramps, its data points inside the ramp must sit on the ramp.
    bf = src.get("battlefinity")
    if bf and bf["bands"]:
        if ramp:
            pts = [x for x in bf["bands"] if lo < x["from"] <= hi]
            if pts and all(abs(x["dmg"] - dmg_at([b], min(x["from"], hi - 1e-6))) <= 1.5 for x in pts):
                sup.append("battlefinity")
        elif w["category"] != "Sniper Rifle":
            hit = [x for x in bf["bands"] if x["from"] <= lo + 2]
            if hit and abs(hit[-1]["dmg"] - b["dmg"]) <= 0.15:
                sup.append("battlefinity")
    # Community database: firing-range measurements inside the band, rounded to whole numbers.
    # Its sniper entries read about 0.8x chest (stomach hits), so they aren't used for snipers.
    cm = src.get("community")
    if cm and w["category"] != "Sniper Rifle":
        inside = [(d, v) for d, v in cm["samples"] if lo + 1 <= d < hi - 1 or (d == lo == 0)]
        good = [d for d, v in inside if abs(v - dmg_at([b], d)) <= 1.0]
        bad = [(d, v) for d, v in inside if abs(v - dmg_at([b], d)) > 1.0]
        if good:
            sup.append("community")
        if bad:
            notes.append({"source": "community", "measured": bad})
    # rnkd.gg: base damage (first band), truncated to whole numbers
    r = src.get("rnkd")
    if i == 0 and r and r.get("damage") is not None and abs(r["damage"] - b["dmg"]) < 1.0:
        sup.append("rnkd")
    # EA patch notes: a patched band with the same start and value
    for pb in src.get("patch_bands") or []:
        if abs(pb["from"] - lo) <= 1.5 and abs(pb["dmg"] - b["dmg"]) <= 0.6:
            sup.append("patch")
            break
    return sup, notes


# ---------------------------------------------------------------- build

def build():
    bt = load("bf6tracker", parse_bf6tracker, lambda o: o["name"])
    comp = load("companion", parse_companion, lambda o: o["name"])
    bfin = load("battlefinity", parse_battlefinity, lambda o: o.get("gun"))
    rnkd = load("rnkd", parse_rnkd, lambda o: o["name"])
    cpath = os.path.join(CACHE, "community", "index.html")
    community = parse_community(cpath) if os.path.exists(cpath) else {}
    patches = json.load(open(PATCHES)) if os.path.exists(PATCHES) else {"patches": []}

    # Keep existing weapon ids so shared links keep working.
    old_ids = {}
    if os.path.exists(OUT):
        old_ids = {norm(w["name"]): w["id"] for w in json.load(open(OUT))["weapons"]}
    patch_by_id = {}
    for p in patches["patches"]:
        for wid, ch in p["changes"].items():
            patch_by_id.setdefault(wid, {}).update({k: v for k, v in ch.items() if not k.startswith("_")})

    weapons = []
    for key, t in sorted(bt.items()):
        if t["name"] in EXCLUDE:
            continue
        wid = old_ids.get(key) or re.sub(r"[^a-z0-9]+", "-", t["name"].lower()).strip("-")
        c, bf, r, cm = comp.get(key), bfin.get(key), rnkd.get(key), community.get(key)
        cat = {"Sidearm": "Pistol"}.get(t.get("Class"), t.get("Class"))
        w = {"id": wid, "name": c["name"] if c else t["name"], "category": cat}
        mag_m = re.match(r"(\d+)(?:\+(\d+))?", t.get("Magazine", ""))

        cands = {
            "rpm": {"bf6tracker": num(t.get("Fire rate")), "companion": num((c or {}).get("ROF (RPM)")),
                    "battlefinity": (bf or {}).get("rpm"), "rnkd": (r or {}).get("rpm"), "community": (cm or {}).get("rpm")},
            "velocity": {"bf6tracker": num(t.get("Muzzle velocity")), "companion": num((c or {}).get("Bullet velocity")),
                         "battlefinity": (bf or {}).get("bv"), "rnkd": (r or {}).get("velocity")},
            "mag": {"bf6tracker": float(mag_m.group(1)) if mag_m else None, "companion": num((c or {}).get("MAG")),
                    "battlefinity": (bf or {}).get("mag_size"), "rnkd": (r or {}).get("mag"), "community": (cm or {}).get("mag")},
            "reload": {"bf6tracker": num(t.get("Tactical reload")), "companion": num((c or {}).get("Reload")),
                       "battlefinity": (bf or {}).get("reload"), "rnkd": (r or {}).get("reload")},
            "ads": {"companion": num((c or {}).get("ADS time")), "battlefinity": (bf or {}).get("ads"), "rnkd": (r or {}).get("ads")},
            "hsMult": {"bf6tracker": num(t.get("Headshot multiplier")), "battlefinity": (bf or {}).get("hsmultiplier"),
                       "rnkd": (r or {}).get("hsMult"), **({"player": PLAYER_TESTS[key]["hsMult"]} if "hsMult" in PLAYER_TESTS.get(key, {}) else {})},
            "limbMult": {"bf6tracker": num(t.get("Limb multiplier")),
                         "patch": None if key in LIMB_CLASS_EXCEPTIONS else LIMB_BY_CLASS.get(cat),
                         "battlefinity": round(bf["simple_damage"][0]["stomach"] / bf["simple_damage"][0]["chest"], 2)
                         if bf and bf.get("simple_damage") and "stomach" in bf["simple_damage"][0] else None},
        }
        for k in ("hipfire", "precision", "control", "mobility"):
            cands[k] = {"companion": num((c or {}).get(k.capitalize())), "battlefinity": (bf or {}).get(k) if (bf or {}).get(k, 0) <= 100 else None}
        for k, v in patch_by_id.get(wid, {}).items():
            if k in cands:
                cands[k]["patch"] = v

        w["sources"], w["alt"] = {}, {}
        for k, cs in cands.items():
            val, agree, alt = pick(cs, TOL[k])
            if k == "velocity" and val is not None:
                val = round(val)
            w[k] = val
            if agree:
                w["sources"][k] = agree
            if alt:
                w["alt"][k] = alt
        if mag_m and mag_m.group(2):
            w["chamber"] = int(mag_m.group(2))
        w["reloadEmpty"] = clean(num(t.get("Empty reload")))
        if c:
            w["recoilV"] = clean(num(c.get("Vertical recoil")))
            w["recoilH"] = clean(num(c.get("Horizontal recoil")))
            u = c.get("Unlock")
            if u and u != "Not documented":
                w["unlock"] = u

        # Damage: BF6 Tracker's bands, each annotated with the sources that agree.
        src = {"companion": c, "battlefinity": bf, "community": cm, "rnkd": r,
               "patch_bands": patch_by_id.get(wid, {}).get("damage")}
        bands = []
        for i, b in enumerate(t["bands"]):
            sup, notes = band_support(w, b, i, src)
            nb = dict(b, src=sup)
            if notes:
                nb["disputed"] = notes
            bands.append(nb)
        w["damage"] = bands or None
        weapons.append(w)

    new_ids = set(patches.get("newWeapons", {}).get("ids", []))
    for w in weapons:
        if w["id"] in new_ids:
            w["new"] = True
    weapons.sort(key=lambda w: (CATEGORY_ORDER.index(w["category"]) if w["category"] in CATEGORY_ORDER else 99, w["name"].lower()))

    versions = sorted({t["version"] for t in bt.values() if t.get("version")})
    data = {
        "meta": {
            "generated": dt.date.today().isoformat(),
            "gameData": versions[-1] if versions else None,
            "season": patches.get("season"),
            "categories": CATEGORY_ORDER,
            "sources": [{"id": k, "name": n, "url": u} for k, (n, u) in SOURCE_INFO.items()],
        },
        "weapons": weapons,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w") as f:
        json.dump(data, f, indent=1, ensure_ascii=False)
        f.write("\n")

    bands = [b for w in weapons for b in w["damage"] or []]
    weak = [b for b in bands if len(set(b["src"])) < 2]
    print(f"wrote {OUT}: {len(weapons)} weapons, {len(bands)} damage bands, "
          f"{len(bands) - len(weak)} confirmed by 2+ sources, {len(weak)} by one", file=sys.stderr)
    missing = sorted(set(old_ids) - {norm(w['name']) for w in weapons})
    if missing:
        print(f"warn: weapons in the previous build but not in BF6 Tracker: {missing}", file=sys.stderr)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fetch", action="store_true", help="download fresh pages into .cache/ first")
    ap.add_argument("--delay", type=float, default=1.0, help="seconds between requests (default 1.0)")
    a = ap.parse_args()
    if a.fetch:
        fetch_all(a.delay)
    build()
