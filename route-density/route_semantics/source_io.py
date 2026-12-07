"""Plain/gzip streams with offsets measured in uncompressed original bytes."""
import gzip
import io
from pathlib import Path


def is_gzip(path):
    path = Path(path)
    with path.open("rb") as stream:
        compressed = stream.read(2) == b"\x1f\x8b"
    if path.suffix.lower() == ".gz" and not compressed:
        raise ValueError(f"not a gzip stream: {path}")
    return compressed


def open_binary(path):
    path = Path(path)
    return gzip.open(path, "rb") if is_gzip(path) else path.open("rb")


def open_text(path, encoding="utf-8-sig", newline=None):
    return io.TextIOWrapper(open_binary(path), encoding=encoding, newline=newline)


def existing_file(root, name, required=True):
    path = Path(root) / name
    if path.is_file():
        return path
    compressed = path.with_name(path.name + ".gz")
    if compressed.is_file():
        return compressed
    if required:
        raise FileNotFoundError(path)
    return None


def resolve_original(original, source_map, source_root=None):
    if original in source_map:
        return Path(source_map[original])
    actual = Path(source_root) / Path(original).name if source_root else Path(original)
    if actual.is_file():
        return actual
    alternate = (actual.with_name(actual.name[:-3]) if actual.name.lower().endswith(".gz")
                 else actual.with_name(actual.name + ".gz"))
    return alternate if alternate.is_file() else actual
