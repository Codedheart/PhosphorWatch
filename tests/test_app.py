"""App / Api logic with a fake window (no GUI needed)."""
import pytest

from phosphor import app as appmod
from phosphor import updater


class FakeWindow:
    def __init__(self):
        self.x, self.y, self.width, self.height = 10, 20, 640, 400
        self.calls, self.on_top, self.title = [], True, ""

    def load_url(self, url): self.calls.append(("url", url))
    def load_html(self, html): self.calls.append(("html", len(html)))
    def set_title(self, t): self.title = t
    def evaluate_js(self, js): self.calls.append(("js", js))
    def resize(self, w, h): self.width, self.height = w, h
    def move(self, x, y): self.x, self.y = x, y
    def clear_cookies(self): self.calls.append(("clear",))
    def destroy(self): self.calls.append(("destroy",))


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("PHOSPHOR_WATCH_DATA", str(tmp_path))
    a = appmod.App()
    a.window = FakeWindow()
    return a


def test_watch_loads_popout_player(app):
    api = appmod.Api(app)
    assert api.watch("https://twitch.tv/Shroud") == {"ok": True}
    assert app.window.calls[-1] == ("url", "https://player.twitch.tv/?channel=shroud&parent=twitch.tv")
    assert app.current == "shroud" and app.cfg["last_channel"] == "shroud"
    assert "shroud" in app.window.title
    assert api.watch("not a name")["ok"] is False
    api.go_home()
    assert app.current == "" and app.window.calls[-1][0] == "html"


def test_favorites(app):
    api = appmod.Api(app)
    assert api.add_favorite("@Lirik")["ok"]
    assert api.add_favorite("lirik")["error"] == "ALREADY A FAVORITE"
    api.add_favorite("shroud")
    api.move_favorite("shroud", -1)
    assert app.cfg["favorites"] == ["shroud", "lirik"]
    api.remove_favorite("shroud")
    assert app.cfg["favorites"] == ["lirik"]
    pushes = [c for c in app.window.calls if c[0] == "js"]
    assert pushes and "__pwPush" in pushes[-1][1]


def test_geometry_respects_minimum(app):
    api = appmod.Api(app)
    api.set_geometry(5, 6, 50, 50)
    assert (app.window.width, app.window.height) == (appmod.MIN_W, appmod.MIN_H)
    assert (app.window.x, app.window.y) == (5, 6)


def test_theme_and_user(app):
    api = appmod.Api(app)
    api.set_theme("amber")
    api.set_theme("nope")
    assert app.cfg["theme"] == "amber"
    api.set_user("Jenny_DC")
    assert app.cfg["user"] == "jenny_dc"
    api.ask_logout()
    assert "SIGN OUT OF ALL SERVICES" in app.window.calls[-1][1]
    api.dialog_action("logout")
    assert app.cfg["user"] == "" and ("clear",) in app.window.calls
    assert app.screen == "home"


def test_update_offer_from_source_points_to_git(app, monkeypatch):
    app.update_rel = updater.Release("v9.9", (9, 9), "https://x/rel", "https://x/z", 1)
    monkeypatch.setattr(updater, "app_dir", lambda: None)
    app.offer_update()
    assert "git pull" in app.window.calls[-1][1]


def test_check_updates_finds_newer(app, monkeypatch):
    monkeypatch.setattr(appmod, "VERSION", "1.0")
    monkeypatch.setattr(updater, "latest_release",
                        lambda: updater.Release("v1.1", (1, 1), "https://x/rel"))
    app.check_updates(manual=False)
    assert app.state()["update_tag"] == "v1.1"


# ---------------------------------------------------------------- launcher / nav
def _last(app, kind):
    return [c for c in app.window.calls if c[0] == kind][-1]


def test_open_services(app):
    api = appmod.Api(app)
    api.open_service("youtube")
    assert app.screen == "web" and app.service == "youtube"
    assert _last(app, "url")[1] == "https://www.youtube.com/"
    api.open_service("twitch")
    assert app.screen == "twitch" and app.window.calls[-1][0] == "html"
    api.open_service("nope")
    assert app.screen == "twitch"


def test_back_out_of_a_stream_unloads_it_and_forward_returns(app):
    api = appmod.Api(app)
    api.open_service("netflix")
    api.leave("https://www.netflix.com/watch/123")     # back at the site's first page
    assert app.screen == "home" and app.window.calls[-1][0] == "html"   # page replaced: playback stops
    api.nav_forward()
    assert app.screen == "web" and _last(app, "url")[1] == "https://www.netflix.com/watch/123"


def test_twitch_back_goes_player_picker_launcher_and_forward_reverses(app):
    api = appmod.Api(app)
    api.open_service("twitch")
    api.watch("shroud")
    api.leave("https://player.twitch.tv/?channel=shroud&parent=twitch.tv")
    assert app.screen == "twitch"
    api.nav_back()
    assert app.screen == "home"
    api.nav_back()                      # nothing further back than the launcher
    assert app.screen == "home"
    api.nav_forward()
    assert app.screen == "twitch"
    api.nav_forward()
    assert app.screen == "web" and app.current == "shroud"
    api.nav_forward()                   # forward stack used up
    assert app.current == "shroud"


def test_new_choice_clears_forward(app):
    api = appmod.Api(app)
    api.open_service("plex")
    api.go_home("https://app.plex.tv/desktop#!/x")
    api.open_service("hulu")
    api.go_home("https://www.hulu.com/hub/home")
    api.nav_forward()
    assert app.service == "hulu"
    api.leave("https://www.hulu.com/hub/home")
    api.nav_forward()
    assert app.service == "hulu"
    assert not app._fwd


def test_login_mode_ends_when_site_leaves_sign_in(app):
    api = appmod.Api(app)
    api.login("plex")
    assert app.login_mode and _last(app, "url")[1] == "https://app.plex.tv/auth"
    app._track("https://app.plex.tv/desktop")
    assert not app.login_mode
    api.login("twitch")
    api.signed_in("twitch")
    assert app.screen == "twitch"


def test_track_follows_twitch_player(app):
    app.screen, app.service = "web", "twitch"
    app._track("https://player.twitch.tv/?channel=Lirik&parent=twitch.tv")
    assert app.current == "lirik"
    app._track("https://www.twitch.tv/directory")
    assert app.current == ""


def test_popup_steps_down_from_on_top_without_touching_the_window(app, monkeypatch):
    calls = []
    monkeypatch.setattr(appmod.winapi, "set_topmost_async", lambda h, on: calls.append(on))
    app.window.calls.clear()
    app.cfg["on_top"] = True
    app.popup_opened()
    appmod.Api(app).popup_closed()
    appmod.Api(app).popup_closed()         # only once per pop-up
    assert calls == [False, True]
    assert app.window.calls == []          # no evaluate_js etc. from inside the pop-up event
    app.cfg["on_top"] = False
    app.popup_opened()
    app.popup_closed()
    assert calls == [False, True]          # pinning off: nothing to change


def test_drm_warning_once(app):
    api = appmod.Api(app)
    api.open_service("netflix")
    api.drm_missing("netflix", "https://www.netflix.com/browse")
    js = [c for c in app.window.calls if c[0] == "js" and "dialog" in c[1]]
    assert len(js) == 1 and "NETFLIX MAY NOT PLAY HERE" in js[0][1]
    api.drm_missing("netflix", "https://www.netflix.com/browse")
    assert len([c for c in app.window.calls if c[0] == "js" and "dialog" in c[1]]) == 1


def test_app_order_saved_and_completed(app):
    api = appmod.Api(app)
    api.set_app_order(["plex", "bogus", "twitch"])
    order = app.cfg["app_order"]
    assert order[:2] == ["plex", "twitch"] and set(order) == set(appmod.services.KEYS)


def test_scripts_run_without_evals_wrapper(app):
    """pywebview's evaluate_js goes through eval(), which YouTube refuses."""
    ran = []
    app.window.run_js = lambda js: ran.append(js) or "value"
    app._patch_evaluate()
    assert app.window.evaluate_js("1 + 1") == "value" and ran == ["1 + 1"]


def test_overlay_is_added_on_every_service_page(app):
    app.window.get_current_url = lambda: "https://www.youtube.com/"
    appmod.Api(app).open_service("youtube")
    app._on_loaded()
    js = app.window.calls[-1][1]
    assert "pwBuildOverlay" in js and '"set_geometry"' in js
