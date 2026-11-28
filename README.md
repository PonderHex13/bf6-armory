# BF6 Armory

Weapon stats for every Battlefield 6 multiplayer weapon (68 as of Season 5). It covers damage dropoff, time to kill, fire rate, velocity, magazine, reload and ADS. You can compare up to 6 weapons on one chart.

It's a static site (plain HTML/CSS/JS), with no build step and no dependencies.

## Run locally

```sh
python3 -m http.server 8000
# open http://localhost:8000
```

You need a local server because browsers block `fetch()` of `data/weapons.json` from `file://`.

## Deploy

The site is published with GitHub Pages from the public GitHub mirror. In the GitHub repo, go to **Settings → Pages → Deploy from a branch → `master` / `(root)`**. `.nojekyll` tells GitHub to serve the files as they are. Any other static host also works: upload `index.html`, `assets/` and `data/`.

## Checking the page in a browser

`tools/ui_check.py` serves the site locally, drives headless Chromium with [Playwright](https://playwright.dev/python/) (hovers the chart, switches settings, opens a weapon row) and saves screenshots for desktop and phone. It exits with an error if the page logs any JavaScript errors.

```sh
python3 -m venv .venv && .venv/bin/pip install playwright && .venv/bin/playwright install chromium
.venv/bin/python tools/ui_check.py            # screenshots go to .screenshots/
```

## Updating the data

```sh
python3 tools/build_data.py --fetch   # re-download source pages into .cache/ and rebuild
python3 tools/build_data.py           # rebuild data/weapons.json from .cache/ only
```

The script uses only the standard library. No single site's data is copied wholesale: every value is cross-checked, and the page shows how many independent sources agree (✓2, ✓3…) or marks it **unconfirmed**.

| Source | Role |
|---|---|
| [BF6 Tracker](https://battlefield6tracker.com/weapons/) | Starting value for each stat: game data (dated on each page), damage ramps, limb and headshot multipliers. Its terms allow light programmatic access. |
| [Battlefield Companion](https://www.companionbattlefield.com/weapons) | Check source: game-file stats; its range tables round damage to the kill threshold, so they confirm shots-to-kill and drop-off distances. |
| [Battlefinity](https://battlefinity.gg/weapon-stats/battlefield) | Check source: per-hit damage, stats, multipliers. |
| [Community database](https://bf6-weapon-stats.vercel.app/) | Check source: firing-range measurements (whole numbers). |
| [rnkd.gg](https://rnkd.gg/battlefield6/weapons/) | Check source: base damage, stats, headshot multipliers. |
| EA patch notes (`data/patches.json`) | Official values: velocities (1.3.3.0), sweet spots, limb multipliers per class, later balance changes. |
| Player tests (`PLAYER_TESTS` in `tools/build_data.py`) | Values confirmed in game, e.g. the Mk 24 headshot multiplier. |

When sources disagree, the value with the most agreeing sources wins; ties go to the higher source in that list. The other values stay in `alt` and show on hover in the weapon's detail row.

Also consulted while building the data: [senseos.gg](https://senseos.gg/wiki/battlefield-6/weapons/) (per-weapon change history) and [oysi.tv](https://oysi.tv/bf6-chart) (pre-June drop-off distances).

### Patch-note changes

Put numbers from official patch notes in `data/patches.json`. They count as one more source (EA), so a patch value that matches the game data confirms it, and one that disagrees shows up in `alt`. The file also lists the season's new weapons, which get the **NEW** badge. Update `season` and `newWeapons` when a new season starts.

`data/weapons.json` is regenerated on every build, so don't edit it by hand. Each weapon's damage is a list of bands `{from, to, dmg, dmgEnd?, src}` (`dmgEnd` marks a linear ramp, `to: null` the last band); the page computes shots to kill and TTK from those and the fire rate.

## Layout

```
index.html            page
assets/app.js         table, filters, compare chart
assets/style.css      styles (dark theme, orange accent)
data/weapons.json     generated weapon data
tools/build_data.py   fetches the sources and cross-checks them
tools/ui_check.py     browser check with screenshots (Playwright)
data/patches.json     numbers from EA patch notes (one of the sources)
```

## License and data

The code (HTML, CSS, JavaScript, Python) is MIT-licensed, see [LICENSE](LICENSE).

The weapon data in `data/` is **not** covered by the MIT license. It's cross-checked from the community sites above and EA's patch notes, and remains subject to their terms. Credit them if you reuse it. `tools/build_data.py` identifies itself to those sites and only runs when you start it.

Fan-made, not affiliated with or endorsed by Electronic Arts or Battlefield Studios. Battlefield and Battlefield 6 are trademarks of Electronic Arts Inc.
