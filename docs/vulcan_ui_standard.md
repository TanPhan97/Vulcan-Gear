# Vulcan UI Standard v1

Shared visual standard for six Vulcan desktop apps: **Vulcan FEA**, **Vulcan Plastic** (PySide6),
**Vulcan Instruct**, **Vulcan Studio**, **Vulcan Promap**, **Vulcan Diagram** (pywebview + WebView2).
Vulcan Cad (Rust, egui) keeps its own theme tokens and has no copy of this file.
Companion docs: `custom_titlebar_guide.md` (title bar), `ui_navigation_guide.md` (3D navigation).
This file is copied verbatim into every repo's `docs/`; change it in all six at once.

## 1. Colour tokens

One table per app is the single source of truth (Qt: `theme.py` `THEMES`; web: `theme.ts` `THEMES`
applied as CSS variables `--snake-case`; Diagram: `styles.css [data-theme]`). No other file may define
chrome colours; components read tokens.

| Token | Dark | Light | Use |
|---|---|---|---|
| `window` | `#1d2025` | `#eef0f3` | window / gutters |
| `base` | `#16191d` | `#ffffff` | inputs, lists |
| `alt` | `#1b1e23` | `#f6f7f9` | zebra rows |
| `panel` | `#23272e` | `#ffffff` | cards |
| `raised` | `#2b3038` | `#f3f4f6` | buttons |
| `text` | `#e4e7eb` | `#1d2228` | text |
| `muted` | `#939ca7` | `#5d5d60` | secondary text |
| `border` | `#363c45` | `#cfd4da` | borders, DWM frame |
| `hover` | `#323843` | `#e6e9ee` | hover background |
| `accent` | `#E69138` | `#E69138` | brand accent |
| `accent_text` | `#1b1b1b` | `#ffffff` | text on accent |
| `accent_hover` | `#f0a04c` | `#d98328` | hover of accent-filled controls |
| `selection` | `#4a3724` | `#f9e4cd` | selected row / item (= accent 25 % over `base`) |
| `danger` | `#d64545` | `#c93636` | errors, destructive, P1 |
| `warn` | `#d9a13b` | `#b9831f` | warnings |
| `ok` | `#6aa84f` | `#4f8f38` | success / pass |
| `view_top` | `#2f353e` | `#ffffff` | 3D background gradient top |
| `view_bottom` | `#121417` | `#d9dee5` | 3D background gradient bottom |
| `cube_face` | `#3a414b` | `#f4f4f4` | ViewCube faces |
| `cube_edge` | `#2f353e` | `#c8ced6` | ViewCube edge/corner bands |
| `cube_label` | `#e4e7eb` | `#444444` | ViewCube face labels |

Web apps may express `selection` as `color-mix(in srgb, var(--accent) 25%, var(--base))`.

Fixed (theme-independent) colours — the only literals allowed outside the token table:

| Name | Value | Use |
|---|---|---|
| Close hover / pressed | `#e81123` / `#f1707a` | title-bar close button |
| Axis X / Y / Z | `#e03c31` / `#3fae49` / `#2f6fde` | axis triad, gizmo, transform fields |
| Shadows | `rgba(0,0,0,.35)` menus, `.45` modals | elevation |

**No blue in chrome.** Blue appears only as axis Z and in user-chosen colour palettes (CMF / swatches).
Highlight, pivot marker, measurement and "special" markers use `accent`; errors use `danger`.
Category palettes in plots/reports must not start with blue.

## 2. Typography

`"Segoe UI", Arial, sans-serif` (Qt: set explicitly on `QApplication`), base **9.5 pt**.
Scale: 8 pt (hints, status bar), 8.5 pt (card titles, 600 weight), 9.5 pt body, 11 pt dialog titles,
15 pt empty-state / About app name. Monospace `Consolas` 8.5 pt.

## 3. Window chrome

- Custom title bar 32 px = menu bar; left: 16–18 px logo + menus; centre: muted title; right: caption
  buttons **46 px** wide, 10×10 glyph, 1 px stroke. Env var `<APP>_NATIVE_TITLEBAR=1` falls back.
- DWM: immersive dark-mode flag follows theme, border colour = `border`.
- Window background at startup must match the **saved** theme (no dark flash in light mode).
- Status bar 24 px, 8 pt text.

## 4. Dialogs

- **About**: logo 56–64 px, app name 15 pt, version in `accent`, one line of description, stack/licence
  line in `muted`, "Vulcan Augmetics R&D", OK button. Translated EN/VI.
- **Settings**: Language (Tiếng Việt / English), Theme (Dark / Light), Autosave & backup (§5), plus
  app-specific options. Opened with `Ctrl+,` and from the File menu.
- **Default button**: filled with `accent`, text `accent_text`; one per dialog. Destructive actions are
  never the default. Buttons of the toolkit (OK, Cancel, Yes, No) follow the app language too.
- Every app ships `logo.svg` + Windows `.ico`.

## 5. Autosave & backup

Same behaviour and wording in every app; the code is shared (`backup.py`, `backup_ui.py` for Qt,
`backup_api.py` + `src/backup/` for React), so change all copies at once.

- **Unsaved changes**: `•` after the document name in the title bar. Closing, New and Open ask
  *Save / Don't save / Cancel*; a failed save keeps the window open and says why.
- **Recovery copies** of unsaved work are always written to the local disk, never into the user's file.
  They are offered at the next start after a crash ("Recover unsaved work") and deleted after a save.
- **Earlier versions** of saved files go to `<backup folder>/<app>/`. `File › Restore from backup…`
  lists them by file and time; the chosen one opens as unsaved work and never overwrites by itself.
- **Settings card**: autosave on/off and minutes, keep earlier versions on/off, how many, backup folder
  with *Browse… / Default / Open folder*. A folder that cannot be written is refused with the reason.
- **File changed elsewhere** (AI through MCP, another window, another PC): never overwritten silently.

## 6. Shortcuts (common)

| Action | Key |
|---|---|
| New / Open / Save / Save As | Ctrl+N / Ctrl+O / Ctrl+S / Ctrl+Shift+S |
| Undo / Redo | Ctrl+Z / Ctrl+Y |
| Toggle theme | Ctrl+T (Diagram: also Ctrl+Shift+D) |
| Settings | Ctrl+, |
| Fit | F, middle double-click |
| Standard views | Ctrl+1…7 = Front, Back, Left, Right, Top, Bottom, Iso |

3D navigation per `ui_navigation_guide.md`: left = select only, middle = rotate about pick point,
Ctrl+middle pan, Shift+middle zoom, Alt+middle roll, wheel zooms to cursor.

## 7. Checklist for a UI change

1. New colour? Add a token (both themes) instead of a literal.
2. Works in **both** themes (ViewCube, triad, overlays, plots update on theme switch).
3. Strings translated EN + VI.
4. No blue outside §1 exceptions.
