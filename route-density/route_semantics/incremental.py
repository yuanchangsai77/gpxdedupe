"""Upgrade existing artifacts; no routing unless `run` is explicitly selected."""
import argparse
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    prepare = commands.add_parser("prepare", help="Extract verified business IDs, stored controls and original heights once")
    prepare.add_argument("--database", required=True)
    prepare.add_argument("--cache", required=True)
    prepare.add_argument("--source-root", help="Directory containing original NDJSON basenames")
    prepare.add_argument("--source-map", help="JSON object mapping original absolute source paths to actual paths")
    prepare.add_argument("--id-field", default=None)
    upgrade = commands.add_parser("upgrade", help="Reuse final selections and geometries; add routeid and elevation")
    upgrade.add_argument("--database", required=True)
    upgrade.add_argument("--cache", required=True)
    upgrade.add_argument("--existing-output", required=True)
    upgrade.add_argument("--output-dir", required=True)
    upgrade.add_argument("--dem-dir", help="Optional local HGT/GeoTIFF tiles; never downloaded")
    upgrade.add_argument("--osm", help="Optional OSM XML; only explicit node ele tags are used")
    upgrade.add_argument("--original-match-m", type=float, default=20)
    upgrade.add_argument("--expanded-match-m", type=float, default=80)
    upgrade.add_argument("--business-fields", help="JSON file containing explicit business metric paths and units")
    upgrade.add_argument("--height-gap-m", type=float, default=100)
    smoothing = upgrade.add_mutually_exclusive_group()
    smoothing.add_argument("--smooth-estimates", dest="smooth_estimates", action="store_true",
                           help="Enable smooth same-part estimates (default)")
    smoothing.add_argument("--no-smooth-estimates", dest="smooth_estimates", action="store_false",
                           help="Keep strict matching; leave unresolved elevations missing")
    upgrade.set_defaults(smooth_estimates=True)
    replay = commands.add_parser("run", help="Reuse existing geometry or plan stored controls once per window")
    replay.add_argument("--database", required=True)
    replay.add_argument("--cache", required=True)
    replay.add_argument("--graph-version", required=True)
    replay.add_argument("--url", default="http://127.0.0.1:18989")
    replay.add_argument("--workers", type=int, default=8)
    replay.add_argument("--max-inflight", type=int)
    replay.add_argument("--limit", type=int, default=0)
    apply = commands.add_parser("apply", help="Explicitly apply accepted replay results to a working copy database")
    apply.add_argument("--database", required=True)
    apply.add_argument("--cache", required=True)
    batch = commands.add_parser("batch", help="Process regions sequentially from a JSON list and resume completed regions")
    batch.add_argument("--regions-list", required=True)
    batch.add_argument("--state-file")
    batch.add_argument("--stop-on-error", action="store_true")
    batch.add_argument("--force", action="store_true")
    args = parser.parse_args()
    if args.action == "prepare":
        from .incremental_store import prepare
        source_map = json.loads(Path(args.source_map).read_text()) if args.source_map else None
        result = prepare(args.database, args.cache, source_map, args.source_root, args.id_field)
    elif args.action == "upgrade":
        from .incremental_export import upgrade
        from .business_source import load_fields
        result = upgrade(args.database, args.cache, args.existing_output, args.output_dir,
                         args.dem_dir, args.osm, args.original_match_m,
                         args.expanded_match_m, args.height_gap_m, args.smooth_estimates,
                         business_fields=load_fields(args.business_fields))
    elif args.action == "run":
        from .control_replay import run
        result = run(args.database, args.cache, args.graph_version, args.url,
                     args.workers, args.max_inflight, args.limit)
    elif args.action == "apply":
        from .control_replay import apply
        result = apply(args.database, args.cache)
    else:
        from .region_batch import run_regions
        result = run_regions(args.regions_list, args.state_file, args.stop_on_error, args.force)
    print(json.dumps(result, ensure_ascii=False, allow_nan=False), flush=True)
    if result.get("state") in ("failed", "incomplete"):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
