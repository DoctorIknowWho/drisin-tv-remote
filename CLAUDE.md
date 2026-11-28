# TV Remote

Phone-browser remote for Stremio. `remote.py` (stdlib HTTP server + pynput), `static/index.html` (the whole phone UI), `popup.py` (pairing code on the TV).

- Run tests with `pytest` (pynput is faked; nothing moves).
- Security model is in SECURITY.md: no modifier keys, roles checked server-side. Keep it that way.
- Follow the style guide for any UI change: @docs/style-guide.md
