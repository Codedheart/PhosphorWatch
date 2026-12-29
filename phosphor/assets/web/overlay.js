// Injected into service pages (Twitch, YouTube, Netflix, ...). THEME_CSS / FONT_CSS,
// PW_API and chrome.js are prepended by Python (phosphor/web.py). Everything lives in a
// shadow root so the site's styles and ours can't collide.

function pwLoginCookie() {
  try {
    var m = document.cookie.match(/(?:^|;\s*)login=([^;]+)/);
    return m ? decodeURIComponent(m[1]) : "";
  } catch (e) { return ""; }
}

function pwCanGo(dir) {
  try {
    if (window.navigation) return dir < 0 ? navigation.canGoBack : navigation.canGoForward;
  } catch (e) {}
  return false;
}

function pwBuildOverlay() {
  if (!document.body) return setTimeout(pwBuildOverlay, 50);

  // @font-face must live in the document, not the shadow root
  if (FONT_CSS) {
    var fs = document.createElement("style");
    fs.textContent = FONT_CSS;
    (document.head || document.documentElement).appendChild(fs);
  }

  var host = document.createElement("div");
  host.id = "phosphorwatch-overlay";
  host.style.cssText = "position:fixed;inset:0;pointer-events:none;z-index:2147483647;";
  document.documentElement.appendChild(host);
  var root = host.attachShadow({ mode: "open" });

  var style = document.createElement("style");
  style.textContent = THEME_CSS + [
    ".wrap{position:fixed;inset:0;pointer-events:none;}",
    ".pw-bar{position:absolute;top:0;left:0;right:0;pointer-events:auto;z-index:50;",
    "  transform:translateY(-100%);transition:transform .15s ease;}",
    ".show .pw-bar,.pinned .pw-bar{transform:none;}",
    ".pw-frame{opacity:0;transition:opacity .15s;}",
    ".show .pw-frame,.pinned .pw-frame{opacity:1;}",
    ".pw-grip{pointer-events:auto;}",
    ".pw-grip.se{opacity:0;transition:opacity .15s;}",
    ".show .pw-grip.se,.pinned .pw-grip.se{opacity:1;}"
  ].join("\n");
  root.appendChild(style);

  var wrap = document.createElement("div");
  wrap.className = "wrap";
  root.appendChild(wrap);

  // On the bare Twitch player any mouse movement shows the bar. Full sites
  // (YouTube, Netflix...) have their own header, so there it only appears when
  // the mouse goes to the top edge.
  var playerOnly = location.hostname === "player.twitch.tv";
  var lastUser = null, drmChecked = false;

  var ui = pwMount({
    box: wrap, overlay: true, homeButton: true,
    onState: function (s) {
      wrap.classList.toggle("pinned", !!s.login_mode);
      if (lastUser === null && /(^|\.)twitch\.tv$/.test(location.hostname)) {
        lastUser = s.user;
        checkUser();
        setInterval(checkUser, 2000);
      }
      if (s.service_drm && !drmChecked) { drmChecked = true; checkDrm(s.service); }
    },
    // Back steps through the service's own pages first; at its first page it
    // leaves the service, which unloads the page so nothing keeps playing.
    onBack: function () {
      var api = ui.api(); if (!api) return;
      if (pwCanGo(-1)) history.back(); else api.leave(location.href);
    },
    onForward: function () {
      var api = ui.api(); if (!api) return;
      if (pwCanGo(1)) history.forward(); else api.nav_forward();
    },
    onHome: function () { var api = ui.api(); if (api) api.go_home(location.href); }
  });

  // Track who is signed in to Twitch (Twitch sets a readable `login` cookie).
  function checkUser() {
    var u = pwLoginCookie(), api = ui.api(), s = ui.state();
    // An unreadable/missing cookie never signs us "out".
    if (!api || !s || !u || u === lastUser) return;
    var justSignedIn = !lastUser;
    lastUser = u;
    api.set_user(u);
    if (justSignedIn && s.login_mode) setTimeout(function () { api.signed_in("twitch"); }, 800);
  }

  // Netflix / Hulu need Widevine. Ask the engine up front instead of leaving a black screen.
  function checkDrm(key) {
    if (!navigator.requestMediaKeySystemAccess) { ui.api().drm_missing(key, location.href); return; }
    navigator.requestMediaKeySystemAccess("com.widevine.alpha", [{
      initDataTypes: ["cenc"],
      videoCapabilities: [{ contentType: 'video/mp4; codecs="avc1.42E01E"' }],
      audioCapabilities: [{ contentType: 'audio/mp4; codecs="mp4a.40.2"' }]
    }]).then(function () {}, function () { ui.api().drm_missing(key, location.href); });
  }

  // A sign-in pop-up made the window step down from always-on-top; coming back
  // to the page puts it back on top.
  window.addEventListener("focus", function () { var api = ui.api(); if (api) api.popup_closed(); });

  // Show the bar on mouse activity; hide after a moment unless the mouse is on it.
  var hideT = null, overUi = false;
  function busy() { return overUi || root.querySelector(".pw-menu, .pw-dialog-bg"); }
  function poke(e) {
    if (!playerOnly && e && e.clientY > 36 && !busy()) return;
    wrap.classList.add("show");
    clearTimeout(hideT);
    hideT = setTimeout(function () { if (!busy()) wrap.classList.remove("show"); }, 1800);
  }
  window.addEventListener("mousemove", poke, true);
  ui.bar.addEventListener("mouseenter", function () { overUi = true; poke(); });
  ui.bar.addEventListener("mouseleave", function () { overUi = false; poke(); });
  document.addEventListener("mouseleave", function () {
    if (!busy()) { clearTimeout(hideT); wrap.classList.remove("show"); }
  });
}

pwBridge(PW_API);
pwBuildOverlay();
