"""Create or verify a local inventory from explicit relative input paths."""
import argparse
import hashlib
import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
MAX_BYTES = 2 * 1024 * 1024


def bounded_bytes(path: Path) -> bytes:
    if path.stat().st_size > MAX_BYTES:
        raise ValueError(f"Audit size limit exceeded: {path.name}")
    return path.read_bytes()


def verify_manifest(roots: dict[str, Path], manifest_path: Path) -> dict:
    manifest = json.loads(bounded_bytes(manifest_path))
    changed = []
    for entry in manifest["sources"]:
        root = roots[entry["root_alias"]].resolve()
        path = (root / entry["relative_path"]).resolve()
        if not path.is_relative_to(root):
            raise ValueError("Source path escapes its configured root")
        if path.is_file() != entry["exists"]:
            changed.append(entry["relative_path"])
        elif path.is_file() and hashlib.sha256(bounded_bytes(path)).hexdigest() != entry["sha256"]:
            changed.append(entry["relative_path"])
    return {"status": "UNCHANGED" if not changed else "CONFLICT", "checked_sources": len(manifest["sources"]), "changed": changed}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", required=True, type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--output-dir", type=Path)
    mode.add_argument("--verify", type=Path)
    parser.add_argument("paths", nargs="*")
    args = parser.parse_args()
    if args.verify:
        result = verify_manifest({"data": args.data_root}, args.verify)
        print(json.dumps(result))
        return int(result["status"] != "UNCHANGED")

    out = args.output_dir.resolve()
    if not out.is_relative_to(PROJECT_ROOT):
        raise ValueError("Choose a new output directory inside the project")
    if out.exists() or args.output_dir.is_symlink():
        raise FileExistsError(out)
    if not args.paths:
        parser.error("Provide at least one relative input path")
    root = args.data_root.resolve(strict=True)
    if out.is_relative_to(root):
        raise ValueError("Choose an output outside the data root")
    entries = []
    for name in args.paths:
        path = (root / name).resolve(strict=True)
        if Path(name).is_absolute() or not path.is_relative_to(root):
            raise ValueError("Source path escapes its configured root")
        entries.append(dict(root_alias="data", relative_path=path.relative_to(root).as_posix(),
                            exists=True, sha256=hashlib.sha256(bounded_bytes(path)).hexdigest()))
    out.mkdir(parents=True, exist_ok=False)
    with (out / "source_manifest.json").open("x", encoding="utf-8") as stream:
        json.dump({"sources": entries}, stream, indent=2)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
