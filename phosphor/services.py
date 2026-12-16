"""The streaming services PhosphorWatch can open, shown as tiles on the launcher.

Adding a service = adding one Service(...) to SERVICES. Everything else (the tile,
its place in the grid, back/forward, the overlay bar) follows automatically. New
services are appended to the end of each user's saved tile order.

Icons are 12x12 pixel glyphs drawn in the current palette. They're deliberately
generic pictures (a film strip, a couch...), not the services' logos.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from urllib.parse import urlsplit


@dataclass(frozen=True)
class Service:
    key: str
    name: str
    start_url: str                 # where the tile opens ('' = a built-in screen, see Twitch)
    login_url: str
    hosts: tuple[str, ...]         # sites that belong to this service (subdomains included)
    glyph: tuple[str, ...]
    drm: bool = False              # needs Widevine copy protection to play video
    note: str = ""
    extra: dict = field(default_factory=dict)

    def owns(self, url: str) -> bool:
        host = (urlsplit(url or "").hostname or "").lower()
        return any(host == h or host.endswith("." + h) for h in self.hosts)

    def to_js(self) -> dict:
        d = asdict(self)
        d.pop("extra")
        d["glyph"] = list(self.glyph)
        d["hosts"] = list(self.hosts)
        return d


SERVICES: list[Service] = [
    Service(
        "twitch", "Twitch", "", "https://www.twitch.tv/login", ("twitch.tv",),
        glyph=("....####....",
               "...######...",
               "...######...",
               "....####....",
               ".....##.....",
               ".....##.....",
               ".....##.....",
               "..########..",
               ".#........#.",
               ".#.##...#.#.",
               ".#........#.",
               "..########.."),
        note="Type a channel or pick a favorite.",
        extra={"player": "https://player.twitch.tv/?channel={}&parent=twitch.tv"},
    ),
    Service(
        "youtube", "YouTube", "https://www.youtube.com/",
        "https://accounts.google.com/ServiceLogin?service=youtube&continue=https://www.youtube.com/",
        ("youtube.com", "youtu.be", "accounts.google.com", "google.com"),
        glyph=("...######...",
               "..#......#..",
               ".#........#.",
               "#...#......#",
               "#...##.....#",
               "#...###....#",
               "#...###....#",
               "#...##.....#",
               "#...#......#",
               ".#........#.",
               "..#......#..",
               "...######..."),
    ),
    Service(
        "netflix", "Netflix", "https://www.netflix.com/browse", "https://www.netflix.com/login",
        ("netflix.com",), drm=True,
        glyph=("############",
               "#.#.#.#.#.##",
               "############",
               "#..........#",
               "#..........#",
               "#..........#",
               "#..........#",
               "#..........#",
               "#..........#",
               "############",
               "#.#.#.#.#.##",
               "############"),
    ),
    Service(
        "hulu", "Hulu", "https://www.hulu.com/hub/home", "https://auth.hulu.com/web/login",
        ("hulu.com",), drm=True,
        glyph=("............",
               "............",
               "..########..",
               ".#........#.",
               ".#........#.",
               "##.######.##",
               "#.#......#.#",
               "#..######..#",
               "############",
               "#..........#",
               "#..........#",
               ".#........#."),
    ),
    Service(
        "plex", "Plex", "https://app.plex.tv/desktop", "https://app.plex.tv/auth",
        ("plex.tv", "plex.direct"),
        glyph=("############",
               "#..........#",
               "#.##.....#.#",
               "#..........#",
               "############",
               "............",
               "############",
               "#..........#",
               "#.##.....#.#",
               "#..........#",
               "############",
               "............"),
    ),
]

BY_KEY: dict[str, Service] = {s.key: s for s in SERVICES}
KEYS: list[str] = [s.key for s in SERVICES]


# Sign-in providers that services open in a pop-up ("Continue with Google" etc.).
AUTH_HOSTS: tuple[str, ...] = (
    "accounts.google.com", "appleid.apple.com", "facebook.com", "login.microsoftonline.com",
    "login.live.com", "amazon.com", "twitter.com", "x.com", "discord.com",
)


def _host_in(url: str, hosts) -> bool:
    host = (urlsplit(url or "").hostname or "").lower()
    return any(host == h or host.endswith("." + h) for h in hosts)


def popup_stays_in_app(url: str) -> bool:
    """Pop-ups a service opens for its own pages or a sign-in provider must stay in the
    app: they report back to the page that opened them (window.opener), which can't
    work from the user's browser. Anything else (help pages, ads...) goes to the browser."""
    u = (url or "").strip().lower()
    if u in ("", "about:blank"):
        return True            # most sign-in pop-ups open blank, then navigate
    return for_url(url) is not None or _host_in(url, AUTH_HOSTS)


def get(key: str) -> Service | None:
    return BY_KEY.get(key)


def for_url(url: str) -> Service | None:
    """The service a page belongs to, or None for anything else."""
    for s in SERVICES:
        if s.owns(url):
            return s
    return None


def ordered(saved: list | None) -> list[str]:
    """The user's tile order: known keys in their saved order, new services at the end."""
    out = [k for k in (saved or []) if isinstance(k, str) and k in BY_KEY]
    out = list(dict.fromkeys(out))
    return out + [k for k in KEYS if k not in out]
