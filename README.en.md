# WF Companion

[Русская версия → README.md](README.md)

An unofficial companion app for Warframe on PC (built for Windows, also runs on other OSes): cycles and void fissures, invasions, market, a reward-screen scanner with prices, a to-do list with automatic resets, notifications and the "Cephalon Echo" assistant. The interface is Russian by default, with a full English version.

> Fan project, not affiliated with Digital Extremes. Warframe and related names belong to Digital Extremes Ltd.
> The app **does not read game memory, modify game files or automate input**. The reward scanner only looks at a screenshot (like WFInfo/AlecaFrame); everything else uses public APIs.

## Features

| Tab | What it does |
|---|---|
| **Overview** | Cycle rings, counters for fissures/invasions/alerts, Baro, Teshin, Varzia, Darvo, latest news. Cards are clickable. |
| **World** | Cycles (Plains, Orb Vallis, Cambion Drift, Zariman, Duviri), void fissures with filters, invasions, alerts, Baro, Teshin, Varzia, Darvo, Duviri rewards, Kuva, news. |
| **Watching** | Pin an invasion reward, a fissure type/relic or a cycle change: you get a notification (corner toast + sound). |
| **Market** | From warframe.market: best items for ducats, flipping score (0-100), price risers/fallers. |
| **Tasks** | Progress rings (total, daily, sortie, weekly) and a bar per group. Ready-made daily / weekly / sortie list that resets itself (00:00 UTC, sortie 16:00 UTC, Monday 00:00 UTC). Add your own items or remove the ones you don't need. |
| **Reward scanner** | Hotkey F8 on the mission reward screen: reads 1-4 cards and shows cards with platinum, ducats, plat per 100 ducats, sales per 24 h and a "plat / ducats" verdict (the best option is highlighted). Works with different in-game UI themes. |
| **Cephalon Echo** | Animated assistant bottom-left: lines based on live data (Cetus night, Baro, Varzia, Darvo, your pins, market) plus jokes. Topics can be muted in Settings. Rule-based, not an AI model. |
| **Settings** | Platform, refresh rate, notifications, sound, language (Russian / English), tray and autostart, Cephalon topics. |

Also: minimise to tray, start with Windows, a first-run tour, the Cephalon icon in the window and taskbar.

## Quick install (for regular users, Windows)
1. Open the [Releases](https://github.com/ZadrotBot/wf-companion/releases/latest) page and download **`WF-Companion-Setup.exe`**.
2. Run it and click Next → Install → Finish. No Python or Tesseract needed, everything is bundled. No administrator rights required.
3. A shortcut appears on the desktop and in the Start menu.

On first launch Windows may show a blue SmartScreen window ("Unknown publisher"): the app has no paid code-signing certificate. Click **More info → Run anyway**. The source code is open and the installer is built automatically by GitHub from this repository (Actions tab). A portable `WF-Companion-portable.zip` is also provided: unpack and run `WFCompanion.exe`.

## Install from source (for developers, Windows and other OSes)

1. Install **Python 3.9+** from [python.org](https://www.python.org/downloads/) (tick "Add python.exe to PATH"; tkinter comes with it).
2. Download the project (Code → Download ZIP) and unpack it.
3. Open a command prompt in the project folder:
   ```
   py -3 -m pip install -r requirements.txt
   ```
4. Run: double-click `run.bat` or `py -3 -m wfc`.

Without Pillow/pystray the app still works, just without the fancy rings, emblem and tray icon.

### Reward scanner (optional)
1. `py -3 -m pip install -r requirements-scanner.txt`
2. Install [Tesseract OCR](https://github.com/UB-Mannheim/tesseract/wiki) and select the **English** language data during setup (add Russian if your game is in Russian).
3. Run the game in **borderless or windowed** mode: the scanner captures the screen.
4. On the reward screen press **F8** (or the "Scan" button). If it misreads something, press "Calibration (save frames)" and send the frames from the `debug` folder.

Scanner settings live in `%USERPROFILE%\.wfcompanion\scanner.json` (hotkey, ducat rate, etc.).

## Switching to English
**Settings → "Язык / Language" → English**, then restart. The interface, item/node/mission names, timers and Cephalon lines switch to English; the scanner switches to the English game client (Tesseract needs the `eng` data). Untranslated strings stay in Russian and break nothing; the dictionary is `wfc/data/en_ui.json`.

## Where data is stored
Settings, pins, the task list, caches and logs: `%USERPROFILE%\.wfcompanion` (`~/.wfcompanion` elsewhere). Errors go to `error.log`, icon problems to `icon.log`. Add your own Cephalon lines to `cephalon.txt` (one per line).

## Troubleshooting
- **Stale or empty data:** warframestat.us sometimes serves old data; the app then takes fissures, invasions, alerts and Darvo straight from the game. Diagnostics: `py -3 tools\check_world_api.py`, and `py -3 tools\check_market_api.py` for the market.
- **Market tab empty:** the first full pass takes about 25 minutes (service limit is 3 requests/s); afterwards data comes from the cache.
- **Scanner complains about Tesseract:** install it with the language data (see above). If it lives in a non-standard place, set `tesseract_cmd` in `scanner.json`.
- **Python feather on the taskbar:** start via `run.bat` / `wfc_launch.pyw`; the reason is logged in `icon.log`.

## Game icons
In-game icons (screenshots) are not part of the repository: they are Digital Extremes' assets. The app ships its own icons in `wfc/data/icons`; you can drop your own PNG/GIF files into `icons/` (see `icons/README.txt`).

## For developers
```
pip install pytest pillow numpy rapidfuzz opencv-python-headless pytesseract requests
python -m pytest -q tests
```
- `wfc/world.py`, `wfc/market*.py`, `wfc/checklist.py`, `wfc/cephalon.py`, `wfc/scanner/core.py` — UI-free logic covered by tests.
- `wfc/tabs.py`, `wfc/scanner/tab.py` — tkinter tabs; a new tab is a `TabModule` subclass added to `MODULES`.
- `wfc/lang.py` + `wfc/data/en_ui.json` — the English version (Russian is the source language; translation is applied at display time).
- `tools/` — generators for icons, sounds, fonts and name databases.
- `build_exe/` — building the `.exe` (PyInstaller) and the installer (Inno Setup); automated on GitHub by `.github/workflows/release.yml`.
- Publishing to GitHub: [docs/GITHUB.en.md](docs/GITHUB.en.md) · [docs/GITHUB.md](docs/GITHUB.md).

## Data sources and credits
- World state: [api.warframestat.us](https://api.warframestat.us) (WFCD) with the game's official `worldState.php` as a fallback.
- Market: [warframe.market](https://warframe.market). Kuva missions: the 10o.io list.
- Russian names: WFCD data and the Russian Warframe wiki.
- Roboto font (SIL OFL 1.1, license: `wfc/data/fonts/OFL.txt`). Sounds and icons in `wfc/data` are generated by the scripts in `tools/`.

License: MIT, see [LICENSE](LICENSE).

- **Scan summary over the game** — after a scan a short summary slides in at the top of the screen for 10 s (configurable); handy with a single monitor. Mouse-transparent, takes no focus. The game must be windowed or borderless.
