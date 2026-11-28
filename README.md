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

The script uses only the standard library. It merges two community sources:

| Source | Used for |
|---|---|
| [Battlefield Companion](https://www.companionbattlefield.com/weapons) | Stats taken from the game files (RPM, velocity, mag, reload, ADS, recoil), the damage drop-off distances, and sniper and shotgun damage. Its range tables round damage to the shots-to-kill threshold (25 instead of 26), so the per-hit values come from Battlefinity. |
| [Battlefinity](https://battlefinity.gg/weapon-stats/battlefield) | Damage values for all other weapons, split by chest, stomach/limbs and head as in the 1.3.3.0 model. The range distances (9/21/36/75 m) still come from Companion, because Battlefinity rounds them to 10/20/35. Also headshot multipliers, the Season 5 weapons (marked **NEW**) and any gaps. |

Where the two sources disagree on a stat, the site shows Companion's value. Battlefinity's value is kept in `battlefinityDiffers` and shown in the weapon's detail row. Headshot multipliers are the standard-ammo values from `STANDARD_HS` in `tools/build_data.py`, cross-checked against rnkd.gg.

If a site changes its HTML, the parsers in `tools/build_data.py` (`parse_companion`, `parse_battlefinity`) need updating.

Sources used to check the data (not imported):
- [EA patch notes](https://www.ea.com/games/battlefield/battlefield-6/news): 1.3.3.0, 1.4.2.0, 1.4.3.0, 2.1.1.0 and 2.1.2.0.
- [senseos.gg](https://senseos.gg/wiki/battlefield-6/weapons/): per-weapon change history.
- [oysi.tv](https://oysi.tv/bf6-chart): pre-June damage data with exact drop-off distances (9.5 / 21.5 / 37.5 / 75 m).
- [bf6loadouts](https://bf6loadouts.com/weapons): base stats only.
- [rnkd.gg](https://rnkd.gg/battlefield6/weapons/): headshot multipliers for all weapons. Its values match the standard-ammo multipliers in `tools/build_data.py` for 66 of 67 weapons; the exception is the vz. 61.

### Patch-note changes

The scraped sources lag behind balance patches. Put changes from official patch notes in `data/patches.json`; the build script applies them on top of the scraped data, so they survive a re-scrape. Each change records its patch name and source link, and the page shows them in that weapon's detail row. The file also lists the season's new weapons, which get the **NEW** badge. Update `season` and `newWeapons` when a new season starts.

To fix or add a weapon by hand, edit `data/weapons.json` directly (it's regenerated on the next build, so prefer `patches.json`). Each weapon's damage is a list of `{from, to, dmg}` bands, with `to: null` for the last band. The page computes shots to kill and TTK from those bands and the RPM.

## Layout

```
index.html            page
assets/app.js         table, filters, compare chart
assets/style.css      styles (dark theme, orange accent)
data/weapons.json     generated weapon data
tools/build_data.py   scraper and merger
tools/ui_check.py     browser check with screenshots (Playwright)
data/patches.json     patch-note changes applied on top of the scraped data
```

## License and data

The code (HTML, CSS, JavaScript, Python) is MIT-licensed, see [LICENSE](LICENSE).

The weapon data in `data/` is **not** covered by the MIT license. It's compiled from the community sites above (Battlefield Companion, Battlefinity) and EA's patch notes, and remains subject to their terms. Credit them if you reuse it. `tools/build_data.py` identifies itself to those sites and only runs when you start it.

Fan-made, not affiliated with or endorsed by Electronic Arts or Battlefield Studios. Battlefield and Battlefield 6 are trademarks of Electronic Arts Inc.
