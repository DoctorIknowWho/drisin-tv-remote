# TV Remote style guide

Keep it simple. The remote is used in a dark room, one-handed, while watching something.
Every rule here serves that.

## Principles

1. **Big, obvious, dark.** Large tap targets, high contrast text, dark background so the phone doesn't light up the room.
2. **Few buttons on screen.** New features get behavior first (no button), then a spot behind **More ▾**, and only then a new visible button. Admin-only things go in admin sections.
3. **One accent.** Blue marks the single most important action on a screen (OK on the remote, the next step when pairing). Everything else is neutral.
4. **Plain words.** Short labels ("Back", "Next episode"), sentence case, no jargon. Error messages say what to do next.
5. **No dependencies.** One HTML file, inline CSS/JS, inline SVG icons, system fonts. Tkinter for the TV popup.

## Name

- Product name: **TV Remote** (in UI text). The GitHub repo is `drisin-tv-remote`.
- Not affiliated with Stremio: don't use Stremio's logo, purple, or wordmark styling.

## Colors

Same values in `static/index.html` (`:root`) and `popup.py`.

| Token | Hex | Use |
|---|---|---|
| `--bg` | `#111318` | Page / window background |
| `--surface` | `#1d2027` | Buttons, inputs, cards |
| `--surface-2` | `#2a2e37` | Pressed state, dividers, secondary buttons |
| `--fg` | `#eceef3` | Main text and icons |
| `--dim` | `#8d93a1` | Labels, hints, section titles |
| `--acc` | `#5b8cff` | The one primary action; focus rings |
| `--ok` | `#3ccf6e` | Connected |
| `--bad` | `#ff5d5d` | Offline, errors |

## Type

- System UI font (`system-ui, -apple-system, "Segoe UI", sans-serif`). No web fonts.
- Section titles: 12px, uppercase, letter-spacing .12em, `--dim`.
- Button labels: 11–12px under an icon, `--dim`. Text-only buttons: 15–16px, weight 600.
- Inputs: at least 16px (so iOS doesn't zoom).
- Codes and numbers: tabular figures, wide letter-spacing.

## Shape and spacing

- Corner radius 16px for buttons and inputs, 18px for cards. The OK button is a circle.
- Gap of 10px between buttons, 22px above each section title.
- Minimum tap target 56px tall (most buttons are 64px; D-pad cells 78px).
- Page max width 460px, 14px side padding.

## Icons

- Inline SVG `<symbol>`s at the top of `index.html`, used with `<svg class="i"><use href="#i-name"/></svg>`.
- 24×24 grid, 2px stroke, round caps and joins, `currentColor`. Solid shapes (play, next) use class `f`.
- No emoji in buttons. They render differently on every phone.

## Components

- **Remote button:** icon on top, small label under it.
- **D-pad corners:** secondary navigation (Search top-left, Page up/down on the right). No background, `--dim` color. Use an empty corner before adding a new row.
- **Primary button:** `--acc` background, white text. One per screen.
- **More ▾:** text toggle under Playback; collapsed by default; remembered per phone.
- **Status pill:** top right, green dot + "Connected" or red dot + "Offline".
- **TV popup:** big code in six boxes, an expiry bar in `--acc`, short instructions. Readable from the couch (code ≥ 100px).

## Screenshots

`docs/*.png` are the real page rendered with mock data at 390px wide, 2× scale (780px images).
Regenerate them whenever the page's look changes.
