"""Command-line entry points."""
from __future__ import annotations

import argparse


def _types(value):
    return tuple(part.strip().lower() for part in value.split(",") if part.strip())


def parser():
    root = argparse.ArgumentParser(prog="python -m hrs")
    commands = root.add_subparsers(dest="command", required=True)

    harvest = commands.add_parser("harvest")
    harvest.add_argument("--types", type=_types, default=("pdf",))
    harvest.add_argument("--limit", type=int)

    commands.add_parser("extract")
    commands.add_parser("audit")

    flares = commands.add_parser("flares")
    flares.add_argument("input")
    flares.add_argument("output")

    passes = commands.add_parser("passes")
    passes.add_argument("--tle-dir", required=True)

    all_cmd = commands.add_parser("all")
    all_cmd.add_argument("--types", type=_types, default=("pdf",))
    all_cmd.add_argument("--limit", type=int)
    return root


def main(argv=None):
    args = parser().parse_args(argv)
    if args.command == "harvest":
        from .harvest import run
        run(args.types, args.limit)
    elif args.command == "extract":
        from .extract import run
        run()
    elif args.command == "audit":
        from .audit import run
        run()
    elif args.command == "flares":
        from .flares import run
        run(args.input, args.output)
    elif args.command == "passes":
        from .passes import run
        run(args.tle_dir)
    elif args.command == "all":
        from .audit import run as audit
        from .extract import run as extract
        from .harvest import run as harvest
        harvest(args.types, args.limit)
        extract()
        audit()
