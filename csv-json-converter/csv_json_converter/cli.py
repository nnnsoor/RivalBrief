"""Command-line arguments and user-facing messages."""

import argparse
import sys
from pathlib import Path

from .converter import ConversionError, csv_to_json, json_to_csv


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Convert between CSV and JSON, removing duplicate rows."
    )
    commands = parser.add_subparsers(dest="direction", required=True)
    for name, description in (
        ("csv-to-json", "Convert a comma-separated CSV file to JSON."),
        ("json-to-csv", "Convert a JSON array of objects to CSV."),
    ):
        command = commands.add_parser(name, help=description, description=description)
        command.add_argument("source", type=Path, help="input file path")
        command.add_argument("destination", type=Path, help="output file path")

    args = parser.parse_args(argv)
    convert = csv_to_json if args.direction == "csv-to-json" else json_to_csv
    try:
        count = convert(args.source, args.destination)
    except (ConversionError, OSError, UnicodeError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1

    print(f"Wrote {count} row(s) to {args.destination}.")
    return 0
