"""The PhosphorWatch window: an Edge WebView2 window (via pywebview) that opens
streaming services (Twitch, YouTube, Netflix, Hulu, Plex...) from a launcher grid,
with the Phosphor chrome drawn in HTML on top.

Screens: "home" (the app launcher), "twitch" (the built-in Twitch channel picker)
and "web" (a service's own site). Leaving a "web" screen loads a local page in its
place, which unloads the site, so whatever was playing stops.

Python owns settings, window state and the self-updater; the page talks to it
through ``window.pywebview.api`` (the Api class) and Python pushes state back with
``window.__pwPush(...)``.
"""
from __future__ import annotations

import faulthandler
import json
import os
import sys
import threading
import time
import webbrowser
from urllib.parse import parse_qs, urlsplit

from . import services, themes, updater, web, winapi
from .config import APP_NAME, MIN_H, MIN_W, Config, clean_channel, data_dir, profile_dir
from .version import VERSION

UPDATE_CHECK_SEC = 6 * 3600     # re-check GitHub every 6 hours while open
FIRST_CHECK_SEC = 4             # first check shortly after start-up
HANG_SEC = 10                   # watchdog: window unresponsive this long -> hang.log
PLAYER_URL = services.BY_KEY["twitch"].extra["player"]   # Twitch retired /popout/<name>/player
LOGIN_WORDS = ("login", "signin", "sign-in", "auth", "accounts.google.com")


def looks_like_login(url: str) -> bool:
    u = (url or "").lower()
    return any(w in u for w in LOGIN_WORDS)


def version_label() -> str:
    return f"v{VERSION}" if updater.parse_version(VERSION) else "(from source)"


class App:
    def __init__(self) -> None:
        self.cfg = Config()
        if self.cfg["theme"] not in themes.THEMES:
            self.cfg["theme"] = themes.DEFAULT
        self.window = None
        self.screen = "home"                      # "home" | "twitch" | "web"
        self.service = ""                         # key of the service on screen
        self.current = ""                         # Twitch channel on screen
        self.login_mode = False                   # showing a service's sign-in pages
        self._fwd: list[tuple] = []               # screens to return to with Forward
        self._drm_warned: set[str] = set()
        self._drm_url = ""
        self.update_rel: updater.Release | None = None
        self.update_busy: str | None = None
        self._flash: tuple[str, float] | None = None
        self._hwnd = None
        self._closing = False
        self._popup = False

    # ------------------------------------------------------------ lifecycle
    def run(self) -> None:
        import webview   # imported here so tests don't need a GUI backend

        c = self.cfg
        self.window = webview.create_window(
            APP_NAME, html=web.home_html(), js_api=Api(self),
            width=c["width"], height=c["height"], x=c["x"], y=c["y"],
            min_size=(MIN_W, MIN_H), frameless=True, easy_drag=False,
            on_top=bool(c["on_top"]), background_color=themes.get(c["theme"])["bg"],
        )
        self.window.events.loaded += self._on_loaded
        self.window.events.closing += self._on_closing
        self._patch_popups()
        self._patch_evaluate()
        webview.start(self._started, gui="edgechromium", private_mode=False,
                      storage_path=str(profile_dir()), debug="--debug" in sys.argv)

    def _patch_popups(self) -> None:
        """pywebview sends every pop-up to the default browser, which breaks sign-in
        pop-ups ("Continue with Google" on Plex hung: the pop-up can't report back).
        Let WebView2 open those as real pop-up windows instead."""
        try:
            from webview.platforms import edgechromium
        except Exception:          # not on Windows / no WebView2: nothing to patch
            return
        app = self

        def on_new_window_request(_browser, _sender, args):
            uri = str(args.get_Uri())
            if services.popup_stays_in_app(uri):
                # Runs on the UI thread while the page waits for window.open(), so it
                # must not call anything that waits on the window (pywebview's on_top,
                # evaluate_js...). popup_opened() only makes non-blocking Win32 calls.
                app.popup_opened()
                return             # not handled -> WebView2 opens its own pop-up window
            args.set_Handled(True)
            webbrowser.open(uri)

        edgechromium.EdgeChrome.on_new_window_request = on_new_window_request

    def _patch_evaluate(self) -> None:
        """pywebview wraps every script in eval(), and answers the page's api calls that way
        too. YouTube refuses eval (Trusted Types), so the bar was never added there. Run the
        scripts as they are instead; WebView2 hands back the last value just the same."""
        window = self.window
        window.evaluate_js = lambda script, callback=None: window.run_js(script)

    def popup_opened(self) -> None:
        """An always-on-top main window would cover the pop-up, so step down until the
        page gets focus back (Api.popup_closed) or navigates. Called on the UI thread
        from inside WebView2's pop-up event: only the cached hwnd and an async
        SetWindowPos here, nothing that waits on the window."""
        self._popup = True
        if self.cfg["on_top"]:
            winapi.set_topmost_async(self._hwnd, False)

    def popup_closed(self) -> None:
        if not self._popup:
            return
        self._popup = False
        if self.cfg["on_top"]:
            winapi.set_topmost_async(self._hwnd, True)

    def _started(self) -> None:
        """Runs on a worker thread once the window exists."""
        try:
            result = updater.take_result()
        except OSError:
            result = None
        if result == "ok":
            self.flash(f"UPDATED TO {version_label().upper()}", 6)
        elif result == "fail":
            self.flash("UPDATE FAILED - OLD VERSION KEPT", 8)
        time.sleep(0.5)
        self.hwnd()                    # look the window up now, off the UI thread
        if self.cfg["opacity"] < 1:
            winapi.set_opacity(self.hwnd(), self.cfg["opacity"])
        threading.Thread(target=self._update_loop, daemon=True).start()
        threading.Thread(target=self._watchdog, daemon=True).start()

    def _watchdog(self) -> None:
        """If the window stops answering for HANG_SEC, write every thread's stack to
        %APPDATA%\\PhosphorWatch\\hang.log once, so a freeze can be diagnosed."""
        while not self._closing:
            time.sleep(5)
            done = threading.Event()

            def probe():
                try:
                    self.window.evaluate_js("1")
                except Exception:
                    pass
                done.set()

            threading.Thread(target=probe, daemon=True).start()
            if not done.wait(HANG_SEC) and not self._closing:
                try:
                    with open(data_dir() / "hang.log", "w", encoding="utf-8") as f:
                        f.write(f"PhosphorWatch {version_label()} stopped responding at "
                                f"{time.strftime('%Y-%m-%d %H:%M:%S')} "
                                f"(screen={self.screen}, service={self.service}, popup={self._popup})\n\n")
                        f.flush()
                        faulthandler.dump_traceback(file=f, all_threads=True)
                except OSError:
                    pass
                return

    def _on_loaded(self) -> None:
        url = self.window.get_current_url() or ""
        if self.screen == "web" and not url.startswith("http"):
            # WebView2 went back to a built-in page on its own (e.g. before our
            # mouse-button handler was injected): treat it as the launcher.
            self.screen, self.service, self.current, self.login_mode = "home", "", "", False
            return
        if self.screen != "web":
            return
        self.popup_closed()
        self._track(url)
        try:
            problem = self.window.evaluate_js(
                "(function () { try { " + web.overlay_js(API_NAMES)
                + " } catch (e) { return String(e); } })()")
            if problem:
                print("overlay failed:", problem, file=sys.stderr)
        except Exception as e:      # navigated away mid-inject etc.
            print("overlay inject failed:", e, file=sys.stderr)

    def _on_closing(self) -> None:
        self._closing = True
        try:
            w = self.window
            self.cfg.update(x=w.x, y=w.y, width=w.width, height=w.height)
        except Exception:
            pass
        self.save()

    def save(self) -> None:
        try:
            self.cfg.save()
        except OSError:
            pass

    def hwnd(self):
        if not self._hwnd:
            self._hwnd = winapi.find_own_window(APP_NAME)
        return self._hwnd

    # ---------------------------------------------------------------- state
    def state(self) -> dict:
        c = self.cfg
        svc = services.get(self.service)
        s = {
            "screen": self.screen, "service": self.service,
            "service_name": svc.name if svc else "", "service_drm": bool(svc and svc.drm),
            "service_login": bool(svc and svc.login_url), "login_mode": self.login_mode,
            "app_order": c["app_order"],
            "favorites": c["favorites"], "last_channel": c["last_channel"], "theme": c["theme"],
            "on_top": c["on_top"], "opacity": c["opacity"], "user": c["user"],
            "auto_update": c["auto_update"], "current": self.current,
            "version_label": version_label(),
            "update_tag": self.update_rel.tag if self.update_rel else "",
            "update_busy": self.update_busy or "",
        }
        if self._flash and self._flash[1] > time.monotonic():
            s["flash"], s["flash_secs"] = self._flash[0], self._flash[1] - time.monotonic()
        return s

    def push(self, msg: dict) -> None:
        if self.window is None or self._closing:
            return
        try:
            self.window.evaluate_js(f"window.__pwPush && window.__pwPush({json.dumps(msg)})")
        except Exception:
            pass   # page is mid-navigation; it pulls fresh state when it loads

    def push_state(self) -> None:
        self.push({"state": self.state()})

    def flash(self, text: str, secs: float = 4.0) -> None:
        self._flash = (text, time.monotonic() + secs)
        self.push({"flash": text, "secs": secs})

    # ----------------------------------------------------------- navigation
    # _show_* change the screen; the public entry points below also decide what
    # Forward should bring back.
    def _show_home(self) -> None:
        self.screen, self.service, self.current, self.login_mode = "home", "", "", False
        self.window.set_title(APP_NAME)
        self.window.load_html(web.home_html())

    def _show_twitch(self) -> None:
        self.screen, self.service, self.current, self.login_mode = "twitch", "twitch", "", False
        self.window.set_title(f"{APP_NAME} - Twitch")
        self.window.load_html(web.twitch_html())

    def _show_url(self, key: str, url: str, channel: str = "", login: bool = False) -> None:
        self.screen, self.service, self.current, self.login_mode = "web", key, channel, login
        svc = services.get(key)
        self.window.set_title(f"{APP_NAME} - {channel or (svc.name if svc else key)}")
        self.window.load_url(url)

    def _show(self, entry: tuple) -> None:
        kind = entry[0]
        if kind == "home":
            self._show_home()
        elif kind == "twitch":
            self._show_twitch()
        else:
            _k, key, url, channel = entry
            self._show_url(key, url, channel)

    def _here(self, url: str | None = None) -> tuple:
        """The current screen as a Forward entry."""
        if self.screen == "web":
            return ("url", self.service, url or "", self.current)
        return (self.screen,)

    def _track(self, url: str) -> None:
        """Keep service / channel / sign-in state in step with in-site navigation."""
        svc = services.for_url(url)
        if svc and svc.key != self.service and not (self.service == "youtube" and "google." in url):
            self.service = svc.key
        if urlsplit(url).hostname == "player.twitch.tv":
            self.current = clean_channel((parse_qs(urlsplit(url).query).get("channel") or [""])[0])
        elif self.service == "twitch":
            self.current = ""
        if self.login_mode and not looks_like_login(url):
            self.login_mode = False

    def open_service(self, key: str) -> None:
        svc = services.get(key)
        if svc is None:
            return
        self._fwd.clear()
        if key == "twitch":
            self._show_twitch()
        else:
            self._show_url(key, svc.start_url)

    def watch(self, text: str) -> dict:
        name = clean_channel(text)
        if not name:
            return {"ok": False, "error": "NOT A TWITCH CHANNEL NAME"}
        self.cfg["last_channel"] = name
        self.save()
        self._fwd.clear()
        self._show_url("twitch", PLAYER_URL.format(name), channel=name)
        return {"ok": True}

    def login(self, key: str = "twitch") -> None:
        svc = services.get(key)
        if svc is None:
            return
        self._fwd.clear()
        self._show_url(key, svc.login_url, login=True)

    def signed_in(self, key: str) -> None:
        if key == "twitch" and self.screen == "web" and self.login_mode:
            self.flash("SIGNED IN TO TWITCH", 3)
            self._show_twitch()

    def go_home(self, url: str | None = None) -> None:
        """The Apps button: straight to the launcher. Forward comes back here."""
        if self.screen != "home":
            self._fwd.append(self._here(url))
        self._show_home()

    def leave(self, url: str | None = None) -> None:
        """Back from the first page of a service: up one level, stopping playback."""
        if self.screen != "web":
            return self.nav_back()
        was_twitch = self.service == "twitch" and not self.login_mode
        self._fwd.append(self._here(url))
        self._show_twitch() if was_twitch else self._show_home()

    def nav_back(self) -> None:
        """Back on a built-in screen: Twitch picker -> launcher; launcher stays put."""
        if self.screen == "twitch":
            self._fwd.append(("twitch",))
            self._show_home()
        elif self.screen == "web":
            self.leave()

    def nav_forward(self) -> None:
        if self._fwd:
            self._show(self._fwd.pop())

    def ask_logout(self) -> None:
        self._dialog("SIGN OUT OF ALL SERVICES?",
                     "This signs PhosphorWatch out of Twitch, YouTube, Netflix, Hulu, Plex and "
                     "every other service it has open sessions with.\n\nYour favorites and "
                     "settings stay.", [("SIGN OUT", "logout"), ("CANCEL", None)])

    def logout(self) -> None:
        self.window.clear_cookies()
        self.cfg["user"] = ""
        self.save()
        self.flash("SIGNED OUT OF EVERYTHING", 3)
        self._fwd.clear()
        self._show_home()

    def drm_missing(self, key: str, url: str) -> None:
        """A DRM service's page found no Widevine: say so instead of a black screen."""
        if key in self._drm_warned:
            return
        self._drm_warned.add(key)
        self._drm_url = url
        name = services.get(key).name if services.get(key) else key
        self._dialog(f"{name.upper()} MAY NOT PLAY HERE",
                     f"{name} protects its videos with Widevine, and the Windows WebView that "
                     "PhosphorWatch runs on doesn't offer it, so videos will probably refuse to "
                     "start or stay black.\n\nBrowsing and signing in still work. To watch, "
                     "open it in your browser instead.",
                     [("OPEN IN BROWSER", "browser"), ("BACK TO APPS", "home"), ("STAY", None)])

    # --------------------------------------------------------------- window
    def set_opacity(self, value: float) -> None:
        self.cfg["opacity"] = min(1.0, max(0.3, float(value)))
        self.save()
        winapi.set_opacity(self.hwnd(), self.cfg["opacity"])
        self.push_state()

    def toggle_pin(self) -> None:
        self.cfg["on_top"] = not self.cfg["on_top"]
        self.window.on_top = self.cfg["on_top"]
        self.save()
        self.push_state()

    def quit(self) -> None:
        self.window.destroy()

    # -------------------------------------------------------------- updates
    def _update_loop(self) -> None:
        time.sleep(FIRST_CHECK_SEC)
        while not self._closing:
            # from source there's nothing to install; `git pull` updates instead
            if self.cfg["auto_update"] and updater.parse_version(VERSION) and not self.update_busy:
                self.check_updates(manual=False)
            time.sleep(UPDATE_CHECK_SEC)

    def check_updates(self, manual: bool) -> None:
        if manual:
            self.flash("CHECKING FOR UPDATES...", 10)
        try:
            rel = updater.latest_release()
        except Exception as e:
            if manual:
                self.flash((str(e) or "UPDATE CHECK FAILED").upper(), 5)
            return
        mine = updater.parse_version(VERSION)
        if rel and mine and updater.is_newer(rel.version, mine):
            self.update_rel = rel
            self.push_state()
            if manual:
                self._flash = None
                self.offer_update()
        elif manual:
            if not mine:
                self.flash(f"LATEST IS {rel.tag} - GIT PULL" if rel else "NO RELEASES YET", 6)
            else:
                self.flash(f"UP TO DATE ({version_label().upper()})", 4)
        else:
            self.push_state()

    def _dialog(self, title: str, body: str, buttons: list[tuple[str, str | None]]) -> None:
        self.push({"dialog": {"title": title, "body": body, "buttons": buttons}})

    def offer_update(self) -> None:
        rel = self.update_rel
        if rel is None or self.update_busy:
            return
        where = updater.app_dir()
        if where is None:
            self._dialog("UPDATE AVAILABLE",
                         f"{rel.tag} is out. You're running PhosphorWatch from source, so update "
                         "it with `git pull` in the repo folder (or download the zip).",
                         [("DOWNLOAD PAGE", "page"), ("OK", None)])
            return
        problem = updater.location_problem(where)
        if problem:
            self._dialog("CAN'T UPDATE HERE", problem, [("DOWNLOAD MANUALLY", "page"), ("OK", None)])
            return
        if not rel.asset_url:
            self._dialog("UPDATE AVAILABLE", f"{rel.tag} is out but has no {updater.ASSET} yet. "
                         "It may still be building - try again in a few minutes.",
                         [("DOWNLOAD PAGE", "page"), ("OK", None)])
            return
        self._dialog(f"UPDATE {rel.tag} AVAILABLE",
                     f"You have {version_label()}. PhosphorWatch will download the update, "
                     "close, swap in the new files and reopen.\n\nYour favorites, settings and "
                     "Twitch sign-in are saved separately and stay as they are.",
                     [("INSTALL", "install"), ("WHAT'S NEW", "page"), ("LATER", None)])

    def dialog_action(self, action: str) -> None:
        rel = self.update_rel
        if action == "page" and rel:
            webbrowser.open(rel.page_url)
        elif action == "browser" and self._drm_url:
            webbrowser.open(self._drm_url)
            self.leave()
        elif action == "home":
            self._fwd.clear()
            self._show_home()
        elif action == "logout":
            self.logout()
        elif action == "install":
            self._download_and_install()

    def _download_and_install(self) -> None:
        rel = self.update_rel
        if rel is None or self.update_busy:
            return
        stage = updater.staging_dir()
        last = [-1]

        def progress(frac: float) -> None:
            pct = int(frac * 100)
            if pct != last[0]:
                last[0] = pct
                self.update_busy = f"DOWNLOADING {pct}%"
                self.push_state()

        progress(0.0)
        try:
            stage.mkdir(parents=True, exist_ok=True)
            z = updater.download(rel, stage / updater.ASSET, progress=progress)
            new = updater.extract(z, stage / "new")
            self.update_busy = "INSTALLING..."
            self.push_state()
            bat = updater.write_helper(stage, updater.app_dir(), new, rel.tag, os.getpid())
            updater.launch_helper(bat)
        except Exception as e:
            self.update_busy = None
            msg = str(e) if isinstance(e, updater.UpdateError) else type(e).__name__.upper()
            self.flash(f"UPDATE FAILED: {msg}", 8)
            self.push_state()
            return
        self.quit()          # the helper waits for us to exit, then swaps files and restarts us

    def open_data_folder(self) -> None:
        winapi.open_folder(data_dir())


class Api:
    """Everything the page may call, as window.pywebview.api.<name>(...).
    pywebview runs each call on its own worker thread."""

    def __init__(self, app: App) -> None:
        self._app = app

    # state
    def get_state(self):
        return self._app.state()

    def page_ready(self):
        return True

    def set_theme(self, key):
        a = self._app
        if key in themes.THEMES:
            a.cfg["theme"] = key
            a.save()
        a.push_state()

    def set_user(self, name):
        a = self._app
        name = clean_channel(name)
        if name and name != a.cfg["user"]:
            a.cfg["user"] = name
            a.save()
            a.push_state()

    # navigation
    def watch(self, text):
        return self._app.watch(text)

    def go_home(self, url=None):
        self._app.go_home(url)

    def open_service(self, key):
        self._app.open_service(str(key))

    def login(self, key="twitch"):
        self._app.login(str(key))

    def signed_in(self, key):
        self._app.signed_in(str(key))

    def ask_logout(self):
        self._app.ask_logout()

    def leave(self, url=None):
        self._app.leave(url)

    def nav_back(self):
        self._app.nav_back()

    def nav_forward(self):
        self._app.nav_forward()

    def drm_missing(self, key, url=""):
        self._app.drm_missing(str(key), str(url or ""))

    def set_app_order(self, keys):
        a = self._app
        a.cfg["app_order"] = services.ordered(keys if isinstance(keys, list) else [])
        a.save()

    # favorites
    def add_favorite(self, text):
        a = self._app
        name = clean_channel(text)
        if not name:
            return {"ok": False, "error": "NOT A TWITCH CHANNEL NAME"}
        if name in a.cfg["favorites"]:
            return {"ok": False, "error": "ALREADY A FAVORITE"}
        a.cfg["favorites"].append(name)
        a.save()
        a.push_state()
        return {"ok": True}

    def remove_favorite(self, name):
        a = self._app
        if name in a.cfg["favorites"]:
            a.cfg["favorites"].remove(name)
            a.save()
        a.push_state()

    def move_favorite(self, name, delta):
        a = self._app
        favs = a.cfg["favorites"]
        if name in favs:
            i = favs.index(name)
            j = max(0, min(len(favs) - 1, i + int(delta)))
            favs.insert(j, favs.pop(i))
            a.save()
        a.push_state()

    # window
    def popup_closed(self):
        self._app.popup_closed()

    def toggle_pin(self):
        self._app.toggle_pin()

    def set_opacity(self, value):
        self._app.set_opacity(value)

    def minimize(self):
        self._app.window.minimize()

    def close(self):
        self._app.quit()

    def get_geometry(self):
        w = self._app.window
        return {"x": w.x, "y": w.y, "width": w.width, "height": w.height}

    def set_geometry(self, x, y, width, height):
        w = self._app.window
        width, height = max(MIN_W, int(width)), max(MIN_H, int(height))
        if (width, height) != (w.width, w.height):
            w.resize(width, height)
        if (int(x), int(y)) != (w.x, w.y):
            w.move(int(x), int(y))

    def save_geometry(self):
        a = self._app
        w = a.window
        a.cfg.update(x=w.x, y=w.y, width=w.width, height=w.height)
        a.save()

    # updates / misc
    def check_updates(self, manual=True):
        self._app.check_updates(bool(manual))

    def toggle_auto_update(self):
        a = self._app
        a.cfg["auto_update"] = not a.cfg["auto_update"]
        a.save()
        a.push_state()

    def offer_update(self):
        self._app.offer_update()

    def dialog_action(self, action):
        self._app.dialog_action(action)

    def open_data_folder(self):
        self._app.open_data_folder()


API_NAMES = tuple(n for n in vars(Api) if not n.startswith("_"))
