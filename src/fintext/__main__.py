"""Offline environment checks and verified batch analysis."""

from __future__ import annotations

import argparse
import json

from fintext import __version__
from fintext.doctor import PROFILES, inspect_environment


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="fintext")
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)
    doctor = commands.add_parser("doctor", help="Discover local dependencies without network")
    doctor.add_argument("--profile", choices=PROFILES, default="bootstrap")
    analyze = commands.add_parser("analyze-batch", help="Analyze a verified local batch offline")
    for name in ("source-root", "batch-id", "checksums", "output-dir"):
        analyze.add_argument("--" + name, required=True)
    pipeline = commands.add_parser("pipeline", help="Run offline ETL, mock or audited prediction replay")
    source = pipeline.add_mutually_exclusive_group()
    source.add_argument("--source-root", help="Read the pinned historical batch and create a masked copy")
    source.add_argument("--replay-dir", help="Reuse a previous masked historical run without the originals")
    pipeline.add_argument("--batch-size", type=int, default=32)
    pipeline.add_argument("--output-dir", required=True, help="New directory under outputs/")
    args = parser.parse_args(argv)
    if args.command == "pipeline":
        from fintext.pipeline import run

        try:
            return run(args)
        except (OSError, ValueError) as exc:
            print(json.dumps({"status": "failed", "error_class": type(exc).__name__}))
            return 2
    if args.command == "analyze-batch":
        from fintext.analysis import run

        return run(args)
    report = inspect_environment(args.profile)
    print(json.dumps(report, ensure_ascii=True, indent=2))
    return 0 if report["status"] == "READY_FOR_CHECKS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
