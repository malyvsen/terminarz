"""Command-line entry point: `otp-generate [provider]`."""

import argparse
import logging
import sys
from pathlib import Path

from providers_config import DEFAULT_STATE_DIR, load_providers

from .generate import generate_code

__all__ = ["build_parser", "main"]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Print the current login code")
    parser.add_argument("provider", nargs="?", default="uafm")
    parser.add_argument("--state-dir", type=Path, default=DEFAULT_STATE_DIR)
    return parser


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    args = build_parser().parse_args(argv)
    try:
        config = load_providers(args.state_dir)
        print(generate_code(args.provider, config))
    except (FileNotFoundError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0
