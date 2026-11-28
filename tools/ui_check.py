#!/usr/bin/env python3
"""Browser check for BF6 Armory: serves the site, drives headless Chromium, saves screenshots.

    python3 -m venv .venv && .venv/bin/pip install playwright && .venv/bin/playwright install chromium
    .venv/bin/python tools/ui_check.py [output_dir]      # default: .screenshots/

Exits with status 1 if the page logs JavaScript errors or an expected element doesn't appear.
"""
import functools
import http.server
import os
import sys
import threading

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, ".screenshots")
os.makedirs(OUT, exist_ok=True)

class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(QuietHandler, directory=ROOT))
threading.Thread(target=server.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{server.server_port}/"

errors = []
VIEWPORTS = {"desktop": {"width": 1280, "height": 900}, "phone": {"width": 390, "height": 900}}

with sync_playwright() as p:
    browser = p.chromium.launch()
    for vp_name, vp in VIEWPORTS.items():
        page = browser.new_page(viewport=vp)
        page.on("pageerror", lambda e: errors.append(f"[{vp_name}] {e}"))
        page.on("console", lambda m: m.type == "error" and errors.append(f"[{vp_name}] console: {m.text}"))
        shot = lambda name, loc=None: (loc or page).screenshot(path=os.path.join(OUT, f"{vp_name}-{name}.png"))

        # full page with three weapons compared
        page.goto(BASE + "#w=b36a4,m4a1,rspr")
        page.wait_for_selector("#wtable tbody tr.w")
        shot("page", page.locator(".compare"))

        # chart tooltip
        box = page.locator("#chart svg").bounding_box()
        page.mouse.move(box["x"] + box["width"] * 0.45, box["y"] + box["height"] * 0.6)
        page.wait_for_selector("#tip:not([hidden])")
        shot("tooltip")
        page.mouse.move(1, 1)

        # head zone + 50% hits
        page.click('[data-zone="head"]')
        page.click('[data-acc="50"]')
        shot("head-50", page.locator(".compare"))

        # sniper damage chart with sweet spots
        page.goto(BASE + "#w=m2010-esr,psr,l115,interdictor,mini-scout,sv-98&c=dmg")
        page.wait_for_selector("#legend .key")
        shot("snipers", page.locator(".compare"))

        # shotgun note for the head zone
        page.goto(BASE + "#w=m87a1,db-12&z=head&c=dmg")
        page.wait_for_selector("#zoneNote:not([hidden])")

        # expanded weapon row
        page.fill("#q", "mk 24")
        page.locator("#wtable tbody tr.w").first.click()
        page.wait_for_selector("tr.detail")
        shot("detail", page.locator("#wtable"))

        # clear all empties the comparison
        page.fill("#q", "")
        page.click(".clear-btn")
        page.wait_for_selector("#chart .chart-hint")
        shot("empty", page.locator(".compare"))
        page.close()
    browser.close()
server.shutdown()

print(f"screenshots in {OUT}")
if errors:
    print("JavaScript errors:\n  " + "\n  ".join(errors))
    sys.exit(1)
print("no JavaScript errors")
