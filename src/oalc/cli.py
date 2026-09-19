import argparse
import sys

from oalc import catalog as catalog_mod
from oalc.analyze import Report
from oalc.catalog import Catalog, CatalogError, Entry
from oalc.fetch import FetchError
from oalc.manifest import ManifestError
from oalc.paths import Install, Paths
from oalc.pipeline import PipelineError, choose_commit, inspect, prepare

GRADE_TEXT = {
    "green": "green: should work under the oalc host",
    "yellow": "yellow: has native code or install scripts; manual setup likely",
    "red": "red: calls Omarchy commands oalc cannot provide",
}


def print_entry(e: Entry) -> None:
    print(f"{e.name} ({e.id})")
    print(f"  kind:     {e.kind}")
    print(f"  status:   {e.status}")
    print(f"  repo:     {e.repo}")
    print(f"  version:  {e.version or 'unknown'}")
    print(f"  commit:   {e.listing_commit or 'unknown'} ({'verified' if e.verified else 'unverified'})")
    if e.newer_commit:
        print(f"  newer:    {e.newer_commit} (marketplace check: {e.upstream_check}; use --newer)")
    print(f"  tags:     {', '.join(e.tags)}")
    print(f"  stars:    {e.stars}")
    if e.install_note:
        print(f"  note:     {e.install_note}")
    print(f"  {e.description}")


def print_report(r: Report) -> None:
    print(f"compatibility: {GRADE_TEXT[r.grade]}")
    print(f"  kinds:    {', '.join(r.kinds)}")
    print(f"  hyprland: {'yes' if r.uses_hyprland else 'no'}")
    if r.route:
        print(f"  waybar:   {r.route} route" + (f" at {r.scale}x" if r.route == "pixel" else ""))
    for cmd, ok in sorted(r.commands.items()):
        print(f"  command:  {cmd} ({'shimmed' if ok else 'UNSUPPORTED'})")
    for p in sorted(r.omarchy_paths):
        print(f"  path:     {p}")
    for f in r.native_files[:10]:
        print(f"  native:   {f}")
    if len(r.native_files) > 10:
        print(f"  native:   ... {len(r.native_files) - 10} more")
    for f in r.install_scripts:
        print(f"  script:   {f} (not run by oalc; see the plugin README)")


def lookup(paths: Paths, plugin_id: str) -> Entry:
    entry = Catalog.load(paths.catalog_file).get(plugin_id)
    if entry is None:
        raise CatalogError(f"unknown plugin id '{plugin_id}' (try 'oalc search')")
    return entry


def cmd_catalog_update(args, paths: Paths) -> int:
    cat = catalog_mod.download(paths.catalog_file)
    print(f"catalog updated: {len(cat)} entries -> {paths.catalog_file}")
    return 0


def cmd_search(args, paths: Paths) -> int:
    hits = Catalog.load(paths.catalog_file).search(args.query, kind=args.kind)
    for e in hits[: args.limit]:
        mark = "✓" if e.verified else " "
        print(f"{mark} {e.id:45} {e.kind:12} ★{e.stars:<5} {e.description[:60]}")
    if len(hits) > args.limit:
        print(f"... {len(hits) - args.limit} more (use --limit)")
    return 0 if hits else 1


def cmd_info(args, paths: Paths) -> int:
    print_entry(lookup(paths, args.id))
    return 0


def cmd_inspect(args, paths: Paths) -> int:
    entry = lookup(paths, args.id)
    insp = inspect(entry, paths, choose_commit(entry, args.newer, args.commit), Install.locate().shims)
    print(f"{insp.manifest.name} {insp.manifest.version} @ {insp.commit[:12]} ({insp.choice.source})  ({insp.source})")
    print_report(insp.report)
    return 0


def cmd_prepare(args, paths: Paths) -> int:
    entry = lookup(paths, args.id)
    insp, staged, result = prepare(entry, paths, choose_commit(entry, args.newer, args.commit), Install.locate().shims)
    print(f"{insp.manifest.name} {insp.manifest.version} @ {insp.commit[:12]} staged at {staged}")
    print_report(insp.report)
    for rel, n in sorted(result.rewrites.items()):
        print(f"  stripped: {rel} ({n} path{'s' if n > 1 else ''})")
    for key in result.removed_manifest_keys:
        print(f"  stripped: manifest key '{key}'")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="oalc", description="Omarchy plugins, a la carte.")
    sub = parser.add_subparsers(dest="command", required=True)

    cat = sub.add_parser("catalog", help="manage the local marketplace catalog")
    cat_sub = cat.add_subparsers(dest="catalog_command", required=True)
    cat_sub.add_parser("update", help="download the latest catalog").set_defaults(func=cmd_catalog_update)

    search = sub.add_parser("search", help="search the catalog")
    search.add_argument("query", nargs="?", default="")
    search.add_argument("--kind", help="e.g. 'Bar widget', 'Overlay', 'Service', 'Panel'")
    search.add_argument("--limit", type=int, default=25)
    search.set_defaults(func=cmd_search)

    for name, func, help_text in [
        ("info", cmd_info, "show catalog details for a plugin"),
        ("inspect", cmd_inspect, "fetch the verified commit and report compatibility"),
        ("prepare", cmd_prepare, "fetch, strip Omarchy specifics, and stage for install"),
    ]:
        p = sub.add_parser(name, help=help_text)
        p.add_argument("id")
        if name in ("inspect", "prepare"):
            p.add_argument("--newer", action="store_true", help="use the newer upstream commit the marketplace checked")
            p.add_argument("--commit", help="use this exact commit (not checked by the marketplace)")
        p.set_defaults(func=func)
    return parser


def main(argv: list[str] | None = None, paths: Paths | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args, paths or Paths.from_env())
    except (CatalogError, FetchError, ManifestError, PipelineError) as exc:
        print(f"oalc: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
