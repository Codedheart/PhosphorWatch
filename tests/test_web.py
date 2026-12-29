import json
import re

from phosphor import themes, web


def test_palettes_follow_shared_themes():
    pals = web.palettes()
    assert [p["key"] for p in pals] == [k for k, *_ in themes.PALETTES]
    roles = {"fg", "mid", "dim", "glow", "bg", "scan", "warn", "late"}
    for p in pals:
        assert roles <= set(p["colors"])


def test_home_html_is_fully_assembled():
    html = web.home_html()
    assert "/*__" not in html
    assert "var PW_PALETTES = " in html and "pwMount(" in html
    data = re.search(r"var PW_PALETTES = (\[.*?\]);\n", html).group(1)
    assert len(json.loads(data)) == len(themes.PALETTES)


def test_launcher_and_twitch_pages():
    for html in (web.home_html(), web.twitch_html()):
        assert "/*__" not in html and "var PW_SERVICES = " in html
    assert 'id="grid"' in web.home_html()
    assert 'id="chan"' in web.twitch_html()


def test_overlay_js_is_guarded_and_self_contained():
    js = web.overlay_js()
    assert js.startswith("(function(){ if (window.__phosphorWatch) return;")
    assert js.rstrip().endswith("})();")
    for name in ("THEME_CSS", "FONT_CSS", "PW_PALETTES", "pwMount", "pwBuildOverlay"):
        assert name in js


def test_font_is_optional(monkeypatch, tmp_path):
    web.font_css.cache_clear()
    monkeypatch.setattr(web, "VT323", tmp_path / "missing.ttf")
    assert web.font_css() == ""
    assert "var PW_HAS_VT = false;" in web.chrome_js()
    web.font_css.cache_clear()


def test_overlay_uses_nothing_that_youtube_blocks():
    """YouTube enforces Trusted Types: HTML from text, eval and new Function all throw there."""
    code = "\n".join(re.sub(r"//.*", "", web._read(f)) for f in ("chrome.js", "overlay.js"))
    for banned in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "new Function"):
        assert banned not in code, banned


def test_overlay_knows_the_api_methods():
    from phosphor import app
    names = json.loads(re.search(r"var PW_API = (\[.*?\]);\n", web.overlay_js(app.API_NAMES)).group(1))
    assert {"get_state", "get_geometry", "set_geometry", "save_geometry", "close"} <= set(names)
    assert not any(n.startswith("_") for n in names)


def test_side_buttons_never_cancel_pointerdown():
    """Cancelling pointerdown makes the browser drop the mouseup after it, so back/forward did nothing."""
    code = web._read("chrome.js")
    nav = code[code.index("function pwInstallNav"):]
    assert 'if (t !== "pointerdown") e.preventDefault();' in nav
    assert 'if (t === "pointerup" || t === "mouseup") step(e);' in nav
