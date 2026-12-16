from phosphor import services


def test_registry_is_consistent():
    keys = [s.key for s in services.SERVICES]
    assert len(keys) == len(set(keys))
    assert {"twitch", "youtube", "netflix", "hulu", "plex"} <= set(keys)
    for s in services.SERVICES:
        assert len(s.glyph) == 12 and all(len(r) == 12 and set(r) <= {"#", "."} for r in s.glyph)
        assert s.login_url.startswith("https://")
        assert s.key == "twitch" or s.start_url.startswith("https://")
        assert s.owns(s.login_url) and (not s.start_url or s.owns(s.start_url))


def test_for_url():
    assert services.for_url("https://player.twitch.tv/?channel=x").key == "twitch"
    assert services.for_url("https://m.youtube.com/watch?v=1").key == "youtube"
    assert services.for_url("https://www.netflix.com/watch/1").key == "netflix"
    assert services.for_url("https://12-34.abc.plex.direct:32400/").key == "plex"
    assert services.for_url("https://evil-netflix.com/") is None
    assert services.for_url("") is None


def test_popups_that_stay_in_app():
    stay = services.popup_stays_in_app
    assert stay("about:blank") and stay("")
    assert stay("https://accounts.google.com/o/oauth2/v2/auth?client_id=x")
    assert stay("https://app.plex.tv/auth#?code=1")
    assert stay("https://appleid.apple.com/auth/authorize")
    assert not stay("https://support.plex.tv.evil.com/")
    assert not stay("https://example.com/help")


def test_ordered_keeps_saved_order_and_appends_new():
    assert services.ordered(["plex", "twitch"])[:2] == ["plex", "twitch"]
    assert services.ordered(None) == services.KEYS
    assert services.ordered(["x", "plex", "plex", 3]) == ["plex"] + [k for k in services.KEYS if k != "plex"]
