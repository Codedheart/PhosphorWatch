# Changelog

## v1.1.8

- Fixed: the mouse back and forward buttons did nothing. They now go back and forward one page at a
  time in every service, and back from a service's first page returns to the grid.

## v1.1.6

- Fixed: with YouTube open there was no bar at the top and the window couldn't be resized. YouTube
  blocks the way both were being added to the page; they're now added in a way it allows.

## v1.1.3

- Fixed: the app could still freeze when a sign-in pop-up (Continue with Google) opened. Opening
  a pop-up no longer touches the window through pywebview at all; stepping out of always-on-top
  uses a non-blocking Windows call instead.
- If the window ever stops responding for 10 seconds, PhosphorWatch writes where it's stuck to
  `%APPDATA%\PhosphorWatch\hang.log` (send that file along with a bug report).

## v1.1.1

- Fixed: "Continue with Google" (and other pop-up sign-ins, e.g. on Plex) hung after picking an
  account. Sign-in pop-ups used to open in your browser, where they can't report back to the
  app; they now open as a pop-up window of PhosphorWatch. While one is open the main window
  briefly stops being always-on-top so it doesn't cover it.
- Fixed: the app froze when a sign-in pop-up opened (the pop-up handler waited on the
  window's own thread).

## v1.1.0

- PhosphorWatch now opens more than Twitch: **YouTube, Netflix, Hulu and Plex** too, each as a
  tile on a phone-style app grid you can rearrange by dragging. New services can be added later.
- Sign in to each service inside the app (right-click a tile > Sign in...). "Sign out of all
  services" is in the menu.
- Mouse back/forward buttons (and Alt+Left/Right) move through the app. Backing out of a service
  closes what was playing, so nothing keeps running in the background.
- Netflix and Hulu: if the copy protection they need isn't available, the app says so and offers
  to open the page in your browser.
- Twitch keeps its channel box and favorites, now as the Twitch tile's first screen.

## v1.0.2

- Fixed: watching a channel always showed Twitch's "content is unavailable / Browse channels" page. Twitch retired the old pop-out player address, so PhosphorWatch now uses player.twitch.tv.

## v0.1.0

First release.

- Always-on-top, resizable window that plays one Twitch stream with Twitch's own pop-out player (Edge WebView2).
- Sign in to Twitch once inside the app; subscriber / Turbo ad-free viewing applies like in a browser.
- Channel box (name or twitch.tv link) and a favorites list you can reorder.
- Hover bar over the stream: move, channels, menu, always on top, minimize, close. Drag the edges to resize.
- The same 18 CRT palettes as Phosphor XP and Phosphor Count, plus an opacity setting.
- Checks GitHub for new releases and installs them with one click.
