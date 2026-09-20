# oalc install UX — design

Date: 2026-09-20. Status: approved in brainstorming, pending spec review.

Two improvements to `oalc install` for general users (not the author's bar): a sensible
**default Waybar placement** when no position flag is given, and **install by name** with
a yay-style picker. Both surfaced during the v0.1 manual test, where
`oalc install com.omastorm.radar` (no placement flag) defined the module but left it in no
modules list, so it never appeared, and where installing required pasting a full catalog id.

## Goal

- `oalc install <green plugin>` with no flags makes the widget appear at a sensible,
  non-disruptive spot on every bar, movable afterwards.
- `oalc install <name>` resolves a human name to a plugin: one match installs, several
  offer a numbered picker, an exact id installs directly. Scripts stay deterministic.

## Feature 1 — default placement

When `oalc install <plugin>` runs with no `--after`/`--before`/`--replace`:

1. Read the plugin manifest's `barWidget.defaultSection` (`left`/`center`/`right`;
   default `right` when absent) — the plugin author's own hint, already used for the host
   layout in `oalc.layout.add_bar_widget`.
2. **Append the module to the end of that section's modules list on every bar** that
   carries the oalc include, editing the user's config with the existing byte-exact text
   splices. Appending (rather than inserting) means nothing in the user's layout shifts —
   the widget just appears at the end of its section.

Section fallback, per bar: if `modules-<declared-section>` is absent, use the first
existing of `modules-right`, `modules-center`, `modules-left`; if the bar has no modules
lists at all, skip that bar and print a note.

### Flags

- `--after`/`--before`/`--replace MODULE` — override the default with an explicit
  anchored position (existing behavior, unchanged; edits the first bar that lists `MODULE`,
  or `--bar OUTPUT`).
- `--bar OUTPUT` — restrict placement to the bar with that output name, for **both** an
  anchored placement and the default append (e.g. put the widget on one monitor only).
  Without it, an anchored placement edits the first bar that lists `MODULE`, and the
  default append goes to every bar.
- `--no-place` (new) — define the module in `oalc.json` but touch no modules list. This is
  today's no-flag behavior, kept for people who hand-place or script their bars. It prints
  the module name and how to add it.

### Placement model and removal

`oalc.waybar.Placement` gains an **append mode**: alongside the anchored modes
(`after`/`before`/`replace`, one bar), an `append` placement carries a `section` and
targets **all** bars. Two new module-level helpers in `oalc.waybar`, mirroring the existing
`add_include`/`place`/`unplace` splice style (splicing bars from the end so earlier offsets
stay valid):

- `append_to_section(text, module, section, bar=None) -> text` — append `module` to the
  end of each bar's `modules-<section>` (with the fallback above); `bar` restricts it to
  the bar with that output name.
- `remove_everywhere(text, module) -> text` — remove `module` from any modules list of any
  bar it appears in (byte-exact when nothing else changed).

`oalc.installer` records the placement it made in `installed.json` (either the anchored
`Placement` as today, or the `append`/section marker). On `remove`, an anchored placement
is reversed with `unplace` as today; an `append` placement is reversed with
`remove_everywhere`, so it comes off every bar cleanly no matter how many it went onto.
Reinstall keeps a single placement (existing behavior).

JSONC/unparseable config is unchanged: no edit, print the module name and the include line
to add by hand (raises `ManualEdit`, already handled).

## Feature 2 — install by name

A shared resolver maps the CLI's plugin argument to a catalog `Entry`, used by
`install`, `inspect`, and `prepare` (all take a plugin argument and benefit equally):

`resolve(catalog, query, *, interactive, out) -> Entry`

1. If `query` is exactly a catalog id (`catalog.get(query)` is not None and not built-in)
   → that entry, no picker. Power users and scripts keep pasting full ids.
2. Otherwise `catalog.search(query)` (the existing matcher: id/name/description/tag,
   built-ins excluded, sorted by stars):
   - **0 results** → `CatalogError("no plugin matches '<query>' (try 'oalc search')")`.
   - **1 result** → that entry.
   - **many** → if `interactive`, show the picker and return the chosen entry; else
     `CatalogError("'<query>' matches N plugins; pass an exact id or run without -y")`.

`interactive` is true when stdin is a TTY and `-y/--yes` was not given.

### Picker

Numbered, yay-style, **catalog data only** (id, name, kind, stars, `✓` when verified,
truncated description). It does **not** show the compatibility grade — that needs a network
fetch+analyze and appears afterward in the normal install summary. Capped at the top 25 by
stars, with a `… N more; refine your query` line when truncated. Prompt
`pick a number (q to cancel):`; a valid number returns that entry, `q`/empty/EOF cancels
(`CatalogError("cancelled")`), out-of-range re-prompts.

```
$ oalc install radar
  1  ✓ eduardodallecort.weather-radar   Bar widget  ★219  Live weather radar map in the Omarchy bar
  2    com.omastorm.radar               Bar widget  ★97   Live NEXRAD radar for the Omarchy desktop
==> pick a number (q to cancel): 1
```

After the pick, the existing install flow runs (commit choice / `--newer` offer, fetch,
grade, summary, confirm, place). `--newer`/`--commit`/`--force`/`-y`/`--render`/`--scale`
and the placement flags all still apply to the resolved plugin.

## Units and interfaces

| unit | change |
|---|---|
| `oalc.waybar` | `Placement` gains `append` mode + `section`; add `append_to_section`, `remove_everywhere`; `Waybar.add`/`remove` dispatch on placement kind |
| `oalc.installer` | `_add_to_waybar` computes the default (declared section) when no explicit placement; `remove_plugin` reverses an append via `remove_everywhere`; record the placement kind in `installed.json` |
| `oalc.cli` | new `resolve()`; `cmd_install`/`cmd_inspect`/`cmd_prepare` resolve the argument; `install` gains `--no-place`; the picker reads stdin |
| `oalc.catalog` | no change (`get` + `search` suffice) |

## Errors

| situation | behavior |
|---|---|
| no plugin matches the query | `oalc: no plugin matches '<query>' (try 'oalc search')`, exit 1 |
| many matches, non-interactive or `-y` | `oalc: '<query>' matches N plugins; pass an exact id or run without -y`, exit 1 |
| picker cancelled (`q`/EOF) | `oalc: cancelled`, exit 1 |
| bar has no modules lists | that bar skipped, note printed; other bars still edited |
| declared section list absent on a bar | fall back to right/center/left |
| JSONC/unparseable config | `ManualEdit`: define module, print what to add by hand (as today) |

## Testing

- `tests/test_waybar.py`: `append_to_section` on a single-object config and an array of
  bars; missing-section fallback; `append_to_section` then `remove_everywhere` round-trips
  byte-exact on single-line and multiline configs; a module present on two bars is removed
  from both; JSONC still raises `ManualEdit`.
- `tests/test_installer.py`: install with no placement flag appends to the declared section
  on all bars and records the append; `--no-place` defines the module and edits no modules
  list; `remove` after a default install strips the module from every bar and restores the
  config; a plugin whose `defaultSection` is `left` lands in `modules-left`.
- `tests/test_cli.py`: exact-id shortcut installs without searching; a single fuzzy match
  installs; multiple matches with a fake stdin pick the chosen plugin; 0 matches errors;
  `-y` with multiple matches errors; picker cancel errors; `inspect`/`prepare` resolve the
  same way.

## Out of scope (YAGNI)

Resolving `remove`/`update` against installed-plugin names; fuzzy ranking beyond the
existing star-sorted search; a `--section` override (the manifest hint plus the anchored
flags cover placement).
