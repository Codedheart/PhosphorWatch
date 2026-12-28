# PhosphorWatch

A small always-on-top, resizable window for watching **Twitch, YouTube, Netflix, Hulu and Plex**
without a browser tab open. Pick a service from a phone-style app grid and it opens in the window,
like a pop-out player. Same CRT-terminal look and 18 color palettes as
[Phosphor XP](https://github.com/Codedheart/PhosphorXP) and
[Phosphor Count](https://github.com/Codedheart/PhosphorCount).

<p align="center">
  <a href="docs/demo.mp4"><img src="docs/demo.gif" width="800" alt="Demo of PhosphorWatch: picking a service, typing a Twitch channel and watching it in a window on top"></a>
  <br>
  <a href="docs/demo.mp4">Watch it in full quality</a>
</p>

## Download (no Python needed)

**[⬇ Download the latest version](../../releases/latest)**, then grab **`PhosphorWatch-windows.zip`**
under *Assets*. Right-click it, **Extract All…**, then double-click **`PhosphorWatch.exe`**. If Windows
says "Windows protected your PC", click **More info**, then **Run anyway**.

It runs on Microsoft Edge **WebView2**, which Windows 10 and 11 already include.

## At a glance

<p align="center">
  <a href="docs/infographic.png"><img src="docs/infographic.png" width="640" alt="The PhosphorWatch app grid, the Twitch channel picker and the controls. The same information is written out below."></a>
</p>

## How it works

### The app grid

| | |
|---|---|
| Click a tile | Open that service in the window |
| Drag a tile | Rearrange the grid. The order is saved |
| Right-click a tile | **Open** or **Sign in...** |
| Mouse **back** button | Go back. Inside a service it steps back through its pages; from the service's first page it returns to the grid and **closes what was playing**, so nothing keeps making noise in the background |
| Mouse **forward** button | Go forward again, including back into the service you just left |
| **Alt+Left / Alt+Right** | Same as the mouse buttons |

### Inside a service

| | |
|---|---|
| Mouse at the top edge | The bar slides in (on the Twitch player, any mouse movement shows it): drag the title to move, **⌂** back to the grid, **≡** menu, pin = always on top, minimize, close |
| Right / bottom edge, corner | Resize |
| Right-click the bar (or **≡**) | Palette, opacity, always on top, sign in to this service, sign out of everything, check for updates, open settings folder, exit |

### Twitch

Twitch opens a channel picker: type a channel name or paste any `twitch.tv/...` link, **Enter** or
**WATCH**. **+** saves it to **Favorites**; hover a favorite for ▲ ▼ ✕. The stream plays in
Twitch's own player.

### Signing in, ads and copy protection

Every service is its own website, so it shows exactly what a browser shows. Sign in once per
service (right-click its tile > **Sign in...**, or use the site's own sign-in button) and your
account's benefits apply, e.g. Twitch subs/Turbo or YouTube Premium play without ads. PhosphorWatch
doesn't block ads.

You sign in **inside PhosphorWatch**, not through Chrome or Edge: browsers keep their logins to
themselves. Sign-ins are saved in `%APPDATA%\PhosphorWatch\webview_profile`, so you do it once.
**Sign out of all services** in the menu clears them all.

- **Netflix and Hulu** protect their videos with Widevine DRM. If the WebView can't provide it,
  PhosphorWatch says so when you open them and offers to open the page in your browser instead.
- **YouTube**: Google sometimes refuses to sign in inside apps ("this browser or app may not be
  secure"). YouTube still works signed out.

### Adding a service

Services live in [`phosphor/services.py`](phosphor/services.py). Add one `Service(...)` entry
(name, start page, sign-in page, the sites it uses and a 12x12 pixel icon) and it shows up as a new
tile at the end of everyone's grid, with back/forward and the bar working automatically.

## Updates

The downloaded app checks GitHub for a newer release when it starts (and every few hours). When
there is one, the header shows **UPDATE v1.x >**. Click it, then **INSTALL**: it downloads the
new zip, checks it, closes, swaps in the new files and reopens. If anything goes wrong it puts the
old version back. The menu has **Check for updates** and an option to turn automatic checks off.

Favorites, settings and your sign-ins are stored in `%APPDATA%\PhosphorWatch`, not in the app
folder, so updates never touch them.

The app has to be able to change its own folder, so keep it somewhere you own, like
**Documents** or the **Desktop**. If it's in Program Files (or was opened straight from inside the
zip) it tells you that and where to move it instead of trying.

Releasing: push a tag like `v1.3`. The version shown in the app comes from that tag.

## Run from source

Needs Python 3.10+ from [python.org](https://www.python.org/downloads/). Double-click **`run.bat`**:
the first run makes a private `.venv` with **pywebview** (the only package) and fetches the VT323
font; without the font the app falls back to Lucida Console. `run.bat --debug` opens the WebView
devtools.

## Build the no-Python zip

- **On GitHub:** push a tag like `v1.0`, and the *Build Windows release* workflow attaches
  `PhosphorWatch-windows.zip` to a new Release. *Actions > Build Windows release > Run workflow*
  makes a test build without releasing.
- **Locally:** double-click **`build.bat`**.

Tests: `python -m pytest -q tests`

## How it's put together

- `phosphor/app.py`: the window (pywebview + WebView2), settings, the update flow, and the `Api`
  the page calls through `window.pywebview.api`.
- `phosphor/services.py`: the list of services (tiles).
- `phosphor/assets/web/`: the app grid (`home.html`), the Twitch picker (`twitch.html`), the shared
  chrome (bar, menu, dialogs, drag/resize, back/forward) and the overlay that's injected into
  service pages inside a shadow root.
- `phosphor/themes.py`: the palettes, shared with the sibling apps. `phosphor/updater.py` is the
  same self-updater they use.

## Credits

VT323 font by Peter Hull, SIL Open Font License (downloaded at build time).
Uses [pywebview](https://pywebview.flowrl.com/) (BSD-3-Clause).
