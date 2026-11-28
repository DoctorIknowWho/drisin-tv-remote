# 📺 TV Remote for Stremio

**Control Stremio on your laptop from your phone, with no app to install.**

Lots of people watch Stremio on a laptop plugged into a TV. That's great until you're on the couch and have to get up for the trackpad every time. TV Remote turns any phone on your Wi-Fi into a remote for Stremio. You get a D-pad, one-tap buttons for every Stremio tab, play/pause, and volume, all in the phone's browser.

Roommates can use it too. Their phones get a simple remote, and only your phone (the admin) gets full mouse and keyboard control.

<p align="center">
  <img src="docs/screenshot.png" width="260" alt="The remote, as a standard user sees it">
  &nbsp;&nbsp;
  <img src="docs/pairing.png" width="260" alt="Pairing a phone">
</p>

## Features

- **Made for Stremio:** one-tap buttons for Home, Discover, Library, Calendar, Add-ons, Settings and Search. They use Stremio's own keyboard shortcuts, so they work from any screen.
- **D-pad:** arrow keys (hold to repeat), OK, and **Back** to the previous screen
- **Playback:** play/pause and fullscreen, plus a **More** row (hidden until you open it) for next episode, subtitles on/off and the audio track menu
- **Finds Stremio for you:** before each button press, the remote brings the Stremio window to the front, so presses don't end up in another app
- **Volume:** changes the laptop's system volume, so it works over HDMI
- **Touchpad and typing** (admin by default): move the mouse, click, scroll, and type searches from your phone
- **Roles for roommates:** new phones get the standard remote. You choose one admin phone, which also gets the touchpad, typing, and a panel to remove phones and lock pairing
- **Secure pairing:** each phone pairs once with a code shown on the TV, and can be removed at any time ([details](SECURITY.md))
- **Launch with Stremio:** an optional shortcut starts Stremio and the remote together, and stops the remote when you close Stremio
- Only one dependency ([`pynput`](https://github.com/moses-palmer/pynput)). Works on Windows, macOS and Linux

It's still just keyboard and mouse input, so most of it works with other apps (VLC, a browser) too. The Stremio buttons are Stremio-specific. If you use it with another app while Stremio is open, run with `--no-focus` so the remote doesn't keep switching back to Stremio.

## Quick start

You need [Python 3.10+](https://www.python.org/downloads/) on the laptop that runs Stremio.

```bash
git clone https://github.com/DoctorIknowWho/drisin-tv-remote.git
cd drisin-tv-remote
pip install -r requirements.txt
python remote.py
```

1. Open the link it prints (for example `http://192.168.1.23:8765/`) on your phone. The phone has to be on the same Wi-Fi.
2. Tap **Show code on TV**. A 6-digit code appears on the laptop's screen.
3. Type the code on your phone and tap **Pair**. You only do this once per phone.
4. Make your own phone the admin. On the laptop, run `python remote.py --list-devices` to find its id, then `python remote.py --make-admin <id>`. Your phone switches to the admin layout within a few seconds.

<p align="center"><img src="docs/tv-popup.png" width="480" alt="The pairing code as it appears on the TV"></p>

Use your phone browser's **Add to Home Screen** option and it opens like an app.
(On iPhone, the home-screen app has its own storage, so pair once more from the home-screen icon and make *that* pairing the admin.)

> Tip: `pip install qrcode` and the terminal will show a QR code you can scan instead of typing the link.

## Controls

| Button | Key sent | In Stremio |
|---|---|---|
| ▲ ▼ ◀ ▶ | Arrow keys | Move through menus. ◀/▶ seek in the player |
| OK | Enter | Select |
| Back | Backspace | Go back to the previous screen |
| 🔍 Search (top-left of the D-pad) | 0 | Go to search |
| Page up / Page down (right corners of the D-pad) | Page Up / Page Down | Jump a screen up or down. Stremio's ▲ only reaches rows that are fully on screen, so use Page up to go back up quickly, then the arrows to pick something |
| Home · Discover · Library · Calendar · Add-ons · Settings | 1–6 | Jump to that sidebar tab |
| ⏯ | Space | Play / pause |
| ⛶ | F | Toggle fullscreen |
| − / 🔇 / + | Media volume keys | System volume |
| **More ▾** ⏭ Next episode | Shift+N | Play the next episode |
| **More ▾** CC Subtitles | C | Turn subtitles on or off |
| **More ▾** 🎧 Audio track | A | Open the audio track menu |

Admin only (or for everyone with `--user-can`): touchpad, left/right click, scrolling, a text box for searches, and Backspace / Tab / Enter keys for typing.

> **Tip:** Stremio's arrow-key navigation doesn't reach the left sidebar, so use the Stremio buttons to switch tabs instead.
> Going **up** with ▲ is slow in long lists: Stremio only moves to a row that's fully visible, so it scrolls a little at a time first. **Hold ▲** to glide up row by row and let go on the row you want, or tap **Page up** to jump a whole screen.

## Sharing with roommates

Every phone that pairs starts as a **standard user**: the D-pad, the Stremio buttons, playback and volume. That's everything you need to watch something, without full control of your laptop.

Your admin phone gets the same remote plus a touchpad and a text box for typing searches. You manage everyone from the **Paired phones** panel at the bottom of your admin remote:

<p align="center">
  <img src="docs/admin-remote.png" width="260" alt="The admin-only touchpad and typing controls">
  &nbsp;&nbsp;
  <img src="docs/admin.png" width="320" alt="The admin's Paired phones panel">
</p>

- **Remove** unpairs a phone immediately.
- **Lock** stops new phones from pairing until the remote restarts. Run with `--lock` to make that permanent.

## Options

| Flag | What it does |
|---|---|
| `--with-stremio [PATH]` | Start Stremio too, and stop the remote when Stremio closes. Give Stremio's path if it isn't found automatically |
| `--port 9000` | Change the port (default `8765`) |
| `--no-focus` | Don't bring Stremio to the front before each key press. Use this if you want to control another app while Stremio is open |
| `--lock` | Don't allow new phones to pair. Phones already paired keep working. Recommended once everyone is set up |
| `--list-devices` | Show paired phones and their roles, then exit |
| `--make-admin NAME_OR_ID` | Make this phone the admin, then exit. There's only one admin, so any previous admin becomes a standard user |
| `--demote-admin` | Remove admin from every phone and exit |
| `--user-can CAPS` | What standard users may do: any of `remote`, `touchpad`, `typing` (default `remote`). Example: `--user-can remote,touchpad` |
| `--revoke NAME_OR_ID` | Unpair a phone and exit |
| `--revoke-all` | Unpair every phone and exit |
| `--config-dir PATH` | Where paired phones are saved |
| `--no-auth` | **Insecure.** Turns pairing off, so anyone on your network can control the laptop |
| `--version` | Print the version |

`--make-admin`, `--revoke` and the other device commands work while the remote is running. Run them in a second terminal and they take effect within a few seconds.

## Launch it with Stremio

Make a shortcut that runs the remote with `--with-stremio`, and use it instead of your normal Stremio icon.

**Windows:** right-click the desktop → New → Shortcut, and set the target to:
```
pythonw "C:\path\to\drisin-tv-remote\remote.py" --with-stremio
```
Name it "Stremio", set its icon (Properties → Change Icon → `%LOCALAPPDATA%\Programs\Stremio\stremio-shell-ng.exe`), and pin it to the taskbar.
`pythonw` runs without a console window. Pair your phone once by running `python remote.py` in a terminal first, so you can see the link.

**macOS:** in Automator, create an Application with a "Run Shell Script" action:
```
/usr/bin/python3 /path/to/drisin-tv-remote/remote.py --with-stremio
```
then save it and put it in your Dock.

**Linux:** copy Stremio's `.desktop` file to `~/.local/share/applications/` and change its `Exec=` line to:
```
python3 /path/to/drisin-tv-remote/remote.py --with-stremio
```

> If Stremio is already open when you click the shortcut, Stremio may switch to the window that's already open and the new launch exits right away. In that case the remote stays on (stop it with Ctrl+C or Task Manager) rather than shutting down with Stremio.

## Platform notes

- **Windows:** allow Python through the firewall when it asks (Private networks only).
- **macOS:** System Settings → Privacy & Security → **Accessibility**: allow your Terminal (or Python). Without this, key presses and mouse moves are silently ignored.
- **Linux:** works on X11. `pynput` can't send input on **Wayland**, so log into an "X11 / Xorg" session. The pairing popup needs Tkinter (`sudo apt install python3-tk`). Without it, the code appears in the terminal instead.
- **Focus:** the remote sends ordinary key presses to whatever app is in front, so before each press it brings Stremio to the front if Stremio is running. On macOS this uses `osascript`. On Linux it needs `wmctrl` or `xdotool` (`sudo apt install wmctrl`); without either, keep Stremio in front yourself.

## If the link stops working

You don't need a fixed IP. Home routers usually give the same device the same address again. If the address does change:
- Try `http://<laptop-name>.local:8765/`. This works on iPhones and most computers, but isn't reliable on Android.
- Or run `python remote.py` in a terminal to see the new address or QR code.

Your phone's browser saves the pairing for that exact address, so a new address means pairing again (it takes a few seconds, and an admin phone will need `--make-admin` again).
If `http://<laptop-name>.local:8765/` works on your phone, bookmark that instead. It stays the same even when the IP changes.

## Trying it out? Send feedback

This is an early release. If you try it, please [open an issue](../../issues) with:
- your OS and Stremio version
- your phone and browser
- what you pressed, what you expected, and what happened

Stremio's keyboard shortcuts vary between versions, so reports like "button X does nothing on Stremio 5.x" are especially useful.

## Customizing

To change a button, edit its `data-key` in [`static/index.html`](static/index.html). It can be any name from the `KEYS` dict in [`remote.py`](remote.py) or a single printable character such as `"m"`. Standard users can only press the single characters listed in `REMOTE_CHARS`.
Modifier keys (Ctrl/Alt/Win/Cmd) are deliberately not supported. The one exception is a fixed list of shortcuts in `COMBOS` (currently just Next episode, Shift+N). See [SECURITY.md](SECURITY.md).

## How it works

```
Phone browser ──HTTP──▶ remote.py (on the laptop) ──pynput──▶ keyboard / mouse / media keys ──▶ Stremio
                              │
                              └─▶ popup.py shows pairing codes on the TV
```

`remote.py` is a small Python standard-library HTTP server. It serves `static/index.html` and accepts JSON:

| Endpoint | Purpose |
|---|---|
| `POST /pair/start` | Show a 6-digit code on the laptop's screen |
| `POST /pair/finish` `{"code", "name"}` | Swap the code for a device key (saved on the phone) |
| `POST /api` + header `X-Device-Key` | Send a command. `hello` replies with this phone's `role` and `caps` |
| `POST /admin/devices` | Admin only: list paired phones |
| `POST /admin/revoke` `{"id"}` | Admin only: unpair a phone |
| `POST /admin/pairing` `{"allow"}` | Admin only: allow or block new pairings until restart |

```json
{"type": "key",    "key": "space"}
{"type": "move",   "dx": 12, "dy": -4}
{"type": "click",  "button": "left"}
{"type": "scroll", "dy": -2}
{"type": "text",   "text": "dune"}
{"type": "unpair"}
```

## Security

A paired phone can control your laptop, so this is built for your **trusted home network only**.
Phones must pair with a code shown on the TV. Codes expire, wrong guesses are limited, and the API can't press modifier keys.
Newly paired phones are standard users. Admin can only be granted from the laptop itself.
Read **[SECURITY.md](SECURITY.md)** for the full threat model, its limits (it uses plain HTTP), and how to manage paired devices.

## Development

```bash
pip install pytest
pytest
```

The tests swap `pynput` for a fake, so they don't need a display and don't move your mouse. CI runs them on Windows, macOS and Linux.

TV Remote isn't affiliated with Stremio.

## License

[MIT](LICENSE)
