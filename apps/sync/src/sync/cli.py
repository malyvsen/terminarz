"""Command-line entry point: `run [--provider ID]...` with sync flags."""

import argparse
import logging
import sys
from datetime import date
from pathlib import Path

from .config import DEFAULT_STATE_DIR, load_providers, parse_date
from .run import RunOptions, run_providers

__all__ = ["build_parser", "main"]


def _as_date(raw: str | None) -> date | None:
    try:
        return parse_date(raw)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from exc


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Mirror timetables to Google Calendar")
    parser.add_argument(
        "--provider",
        action="append",
        dest="providers",
        default=None,
        help="Provider ID to sync (repeatable; default: every configured provider)",
    )
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--calendar-id", default=None)
    parser.add_argument("--semester-start", type=_as_date, default=None)
    parser.add_argument("--semester-end", type=_as_date, default=None)
    parser.add_argument("--state-dir", type=Path, default=DEFAULT_STATE_DIR)
    return parser


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    args = build_parser().parse_args(argv)
    try:
        config = load_providers(args.state_dir)
        options = RunOptions(
            providers=tuple(args.providers) if args.providers else None,
            dry_run=args.dry_run,
            calendar_id=args.calendar_id,
            semester_start=args.semester_start,
            semester_end=args.semester_end,
            state_dir=args.state_dir,
        )
        run_providers(config, options)
    except (FileNotFoundError, ValueError, RuntimeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0
