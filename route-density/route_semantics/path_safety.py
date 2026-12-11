"""Reject database/output collisions before creating output files."""
from pathlib import Path

ARTIFACTS = (
    "routes.ndjson", "routes.next.ndjson",
    "routes.geojson", "routes.next.geojson", "decisions.csv", "decisions.next.csv",
    "selected_routes.ndjson", "selected_routes.next.ndjson", "report.json", "report.next.json",
    "run-state.json", "run-state.next.json", "delivery.lock", "elevation-cache.sqlite3",
    "coverage.sqlite3", "preview.html", "preview.next.html",
)


def protect_outputs(inputs, outputs):
    protected = set()
    for item in inputs:
        if item is not None:
            base = str(Path(item).resolve())
            protected.update(base + suffix for suffix in ("", "-wal", "-shm", ".lock", ".runner.lock"))
    for item in outputs:
        if str(Path(item).resolve()) in protected:
            raise ValueError("output paths overlap protected database/cache paths")


def protect_directory(inputs, root):
    protect_outputs(inputs, (Path(root) / name for name in ARTIFACTS))
