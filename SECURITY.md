# Security

TV Remote sends key presses and mouse input to your computer. **Anyone who can use it can effectively control your computer.**
For example, they could open a run dialog and type commands. This document explains how it's protected, and what it doesn't protect against.

## Threat model

TV Remote is built for **one trusted home network**. It defends against:

| Threat | Protection |
|---|---|
| Other devices on your Wi-Fi (guests, roommates, a compromised smart device) | Each phone must be **paired** using a code shown on the laptop's screen. Without a device key, every command is refused. |
| Someone who got hold of your link or bookmark | The link contains no secret. Pairing needs the code that appears on the TV, so the person has to be in the room. |
| Guessing pairing codes | Codes are 6 random digits, are thrown away after **5 wrong tries** or **2 minutes**, and only one exists at a time. New codes have a 10-second cooldown, and each IP address is blocked for a minute after 10 failed attempts. |
| Guessing device keys | Device keys are 256 bits of randomness. Guesses are rate-limited per IP. |
| Malicious websites in a browser on your network (CSRF) | Requests must be `application/json` with a custom header, so browsers won't send them from another site without permission the server never grants. |
| DNS rebinding | The server only responds to requests addressed to an IP address or a local hostname (`localhost`, `name`, `name.local`, ...). |
| A stolen `devices.json` | Only SHA-256 hashes of device keys are stored, never the keys themselves. The file is created with owner-only permissions where the OS supports it. |
| An over-powerful API | Only a fixed list of keys can be pressed. **No modifier keys** (Ctrl, Alt, Win/Cmd), so no shortcuts like Win+R. The only combination it can press is Shift+N (Stremio's next episode), which is hard-coded. Typed text has control characters and newlines removed. |

## What it does *not* protect against

- **Someone on your network who can read your traffic.** The connection is plain HTTP. Anyone with your Wi-Fi password and the right tools could capture a paired phone's device key while it's in use. Use a strong Wi-Fi password and WPA2/WPA3.
- **A paired device that's lost or compromised.** It keeps its access until you unpair it (see below). The admin phone, or a user phone with `touchpad` or `typing`, effectively has full control of the laptop.
- **Untrusted networks.** Don't run it on public, hotel or café Wi-Fi. Everyone there can reach it, and they can request pairing codes (they still can't see the codes, but there's no reason to take the risk).
- **Exposing it to the internet.** Never forward the port on your router or put it behind a tunnel. It was built for your home network only.
- **Anything typed into whatever window has focus.** The remote can't tell which app is in front, so whatever you type goes to that app.

## Roles

Every newly paired phone is a **standard user**. By default a user only has the `remote` capability: the D-pad, OK/Back, play/pause, fullscreen and volume. That's enough to watch something, but not enough to take over the laptop. Users can't use the mouse, can't type text, and can't press single character keys other than `f` (fullscreen), `0`–`6` (Stremio's search and sidebar tabs), `c` (subtitles) and `a` (audio track menu).

One phone can be the **admin**. The admin has every capability (`remote`, `touchpad`, `typing`) and a panel for removing phones and locking pairing.

- **Admin is only granted from the laptop** (`--make-admin`). The pairing code on the TV can never give admin, because anyone in the room can see it. Anyone who can run commands on the laptop already controls it, so this adds no new secret to steal, and no admin password is ever sent over plain HTTP.
- **There's only ever one admin.** Making another phone admin turns the old one back into a user.
- **The server checks the role on every request.** Hiding buttons on the page is only cosmetic.
- **The admin phone can't revoke itself from the panel**, so you can't lock yourself out by accident. Use `--revoke` on the laptop for that.
- `--user-can remote,touchpad,typing` gives users more. Keep in mind that the touchpad alone can click its way into anything on the screen.
- Phones paired before version 1.2 become standard users after upgrading. Run `--make-admin` for your own phone.

## Managing paired devices

```bash
python remote.py --list-devices            # see what's paired, and roles
python remote.py --make-admin a1b2c3       # make this phone the (only) admin
python remote.py --revoke "iPhone"         # unpair by name or id
python remote.py --revoke-all              # unpair everything
python remote.py --lock                    # run without allowing any new pairings
```

A phone can also unpair itself with the **Unpair this phone** link at the bottom of the remote. The admin phone can remove other phones and lock or unlock pairing from the **Paired phones** panel. A lock set there lasts until the remote restarts. Use `--lock` to make it permanent.

Paired devices are saved in:
- Windows: `%APPDATA%\tv-remote\devices.json`
- macOS / Linux: `~/.config/tv-remote/devices.json`

**Tip:** once all your phones are paired, run with `--lock`. Then nobody can pair a new device, even if they're standing in front of the TV.

## `--no-auth`

`--no-auth` turns pairing off completely, so anyone who can reach the port controls the laptop. It's only meant for quick testing on a network you fully control.

## Reporting a vulnerability

Please open a [private security advisory](../../security/advisories/new) on GitHub rather than a public issue.
