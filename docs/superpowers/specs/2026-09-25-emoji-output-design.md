# oalc emoji output — design

Date: 2026-09-25. Status: approved in brainstorming, pending spec review.

Make `oalc`'s CLI output more glanceable by adding emoji to its decision-critical
signals (compatibility grade, command support, verified state, warnings, install/remove
results, host state, errors). Emoji is a restrained layer over the existing text: it
prints only when stdout is an interactive terminal and `NO_COLOR` is unset, and in plain
mode the output is byte-for-byte identical to today.

## Goals

- The important signals pop at a glance: a red grade, an UNSUPPORTED command, the
  unsandboxed-code warning, a failed command.
- Zero cost to scripting: piped/redirected output and `NO_COLOR` stay plain text.
- One source of truth for the gate and the glyph vocabulary.

## Non-goals (YAGNI)

- ANSI color. This is emoji only; `NO_COLOR` is honored as the community opt-out but no
  color codes are emitted.
- An `--emoji`/`--no-emoji` flag. TTY detection + `NO_COLOR` covers it; a flag can come
  later if asked for.
- Emoji on `search` / the numbered picker, on `update`'s per-plugin lines, or on the
  Waybar/host-note `say()` messages (see "Deliberately unchanged").

## Architecture — the `Style` helper

A new `src/oalc/style.py` holds all gating and vocabulary.

```python
@dataclass(frozen=True)
class Style:
    emoji: bool

    @classmethod
    def of(cls, stream) -> "Style":
        tty = False
        try:
            tty = stream.isatty()
        except Exception:
            tty = False
        return cls(emoji=tty and not os.environ.get("NO_COLOR"))
```

- `Style.of(stream)` decides from the **actual stream being written to**, not a global.
  A `StringIO` (tests) or a pipe reports `isatty() == False` → plain. `NO_COLOR` set to
  any non-empty value forces plain even on a TTY.
- The `Style` exposes named helpers that return the emoji **with its trailing space** in
  emoji mode, or today's exact plain text in plain mode. Each helper owns both forms, so
  plain mode is guaranteed byte-identical. Illustrative surface (final names/signatures
  settled in the plan):
  - `grade_line(grade, description)` → `🟢 compatibility: <description>` /
    `compatibility: <grade>: <description>`
  - `command(name, ok)` → `command:  <name>  ✔ shimmed` / `command:  <name> (shimmed)`
    (and `✖ UNSUPPORTED` / `(UNSUPPORTED)`)
  - `verified` → `✅ verified` / `verified`
  - `warn(text)` → `⚠️  <text>` / `<text>` (WARNING) or `warning: <text>` where the
    plain form is prefixed today
  - `pkg(text)`, `installed(id)`, `removed(id)`
  - `host(running)` → `🟢 running` / `running`, `⚫ stopped` / `stopped`
  - `grade_dot(grade)` → `🟢 ` / `` (list-row prefix; `⚪` for unknown)
  - `fail(text)` → `❌ oalc: <text>` / `oalc: <text>`

One small cleanup rides along: `print_entry`, `cmd_search`, `cmd_list`, and `cmd_host`
currently call bare `print()` and bypass `app.out`. They will be routed through `app.out`
so the same stream drives both the text and its `Style`. `app.out` defaults to
`sys.stdout`, so this is behavior-preserving for real runs and for `capsys`-based tests.

## Emoji vocabulary

Emoji mode on the left; plain mode (unchanged from today) on the right.

| Signal | Emoji mode | Plain mode |
|---|---|---|
| Grade green | `🟢 compatibility: should work under the oalc host` | `compatibility: green: should work under the oalc host` |
| Grade yellow | `🟡 compatibility: has native code or install scripts; manual setup likely` | `compatibility: yellow: …` |
| Grade red | `🔴 compatibility: calls Omarchy commands oalc can't provide` | `compatibility: red: …` |
| Command shimmed | `command:  omarchy-x  ✔ shimmed` | `command:  omarchy-x (shimmed)` |
| Command unsupported | `command:  omarchy-x  ✖ UNSUPPORTED` | `command:  omarchy-x (UNSUPPORTED)` |
| Verified (summary/info) | `✅ verified` | `verified` |
| Security warning | `⚠️  Plugins are unsandboxed…` | `Plugins are unsandboxed…` |
| Manual/newer-commit caution | `⚠️  <sha> was not checked…` | `warning: <sha> was not checked…` |
| Install summary header | `📦 <name> <ver> @ <sha>` | `<name> <ver> @ <sha>` |
| Installed result | `✅ installed <id>` | `installed <id>` |
| Removed result | `🗑️  removed <id>` | `removed <id>` |
| Error line (stderr) | `❌ oalc: <msg>` | `oalc: <msg>` |
| Host running | `🟢 running` | `running` |
| Host stopped | `⚫ stopped` | `stopped` |
| List row grade prefix | `🟢 com.omastorm.radar  …` (`⚪` = unknown) | `com.omastorm.radar  …` |

## Per-surface application

All gated on the `Style` built from that surface's output stream.

| surface | change (emoji mode) |
|---|---|
| `installer.report_lines(r, style)` | grade dot replaces the `green:`/`yellow:`/`red:` word-prefix (keeps the description); command lines get `✔`/`✖`. Used by `inspect`, `prepare`, install `_summary`. |
| `installer._summary` | `📦` header, `✅ verified`, `⚠️` on the security `WARNING`. |
| `install_plugin` / `_activate` | `⚠️` on the manual-commit and newer-commit caution lines; `✅ installed <id>` on success. `restarting the oalc host` stays plain (progress, not a signal). |
| `remove_plugin` | `🗑️  removed <id>`. |
| `cmd_list` | grade dot per row (`⚪` unknown); trailing `host:` line uses `🟢 running` / `⚫ stopped`. |
| `cmd_host` status | `🟢 running` / `⚫ stopped`. |
| `cmd_info` / `print_entry` | `✅` on the verified commit line only. |
| `main()` error handler | `❌` prefix, gated on **stderr** (`Style.of(sys.stderr)`). |
| `inspect` / `prepare` | inherit the changes via `report_lines`. |

`report_lines` gains a `style` parameter (every caller already has one to hand).
`GRADE_TEXT` splits so the description is available without the color word; plain mode
reassembles today's exact string.

## Alignment

Emoji cell width varies by font, so:

- Line-**prefix** glyphs (grade line, warning, results, error, host) sit before free
  text — width doesn't affect any following column.
- The only columnar surface touched is `list`, and only with the grade dot at the far
  left. `🟢`/`🟡`/`🔴`/`⚪` are all 2-cell and every row carries one, so the columns after
  the dot stay aligned across rows.
- `search` and the numbered picker are left untouched precisely because their
  fixed-width columns are alignment-sensitive and they already carry a `✓` verified mark
  and `★` stars.

## Deliberately unchanged

- `search` results and the numbered picker (`✓` mark, `★` stars kept as-is).
- `update`'s per-plugin status lines (prose, not glanceable signals).
- Waybar/host-note `say()` messages ("put it in a modules list…", etc.).

## Testing

- **Plain mode is the safety net.** `StringIO` is not a TTY, so every existing test
  (installer's `out=StringIO`; cli via `app.out`/`capsys`) keeps seeing today's exact
  bytes. The current suite (225 passed, 3 skipped) stays green without edits.
- **New emoji-mode tests** construct `Style(emoji=True)` (or force `isatty`) and assert
  the glyphs appear: grade dot on the compatibility line, `✔`/`✖` on commands, `⚠️` on
  the warning, `📦`/`✅`/`🗑️` on headers/results, `🟢`/`⚫` host state, the list-row grade
  prefix, and `❌` on the error path.
- **Gating tests**: `Style.of` returns emoji-off for a non-TTY stream, off when
  `NO_COLOR` is set (even for a TTY), on for a TTY without `NO_COLOR`.
- `uv run pytest` and `make check` green at the end.

## Units and interfaces

| unit | change |
|---|---|
| `src/oalc/style.py` (new) | `Style` dataclass + `Style.of(stream)` gate + named glyph helpers (single source of truth). |
| `src/oalc/installer.py` | `report_lines` takes `style`; `_summary`, `install_plugin`/`_activate`, `remove_plugin` emit glyphs via the installer's `Style`. |
| `src/oalc/cli.py` | `print_entry`/`cmd_search`(no glyph)/`cmd_list`/`cmd_host` route through `app.out`; `cmd_list`, `cmd_host`, `cmd_info` add glyphs; `main()` error path uses a stderr `Style`. |
