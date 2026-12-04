"""Validate, clean, and convert tabular file data."""

import csv
import json
from collections.abc import Iterator
from contextlib import contextmanager
from math import isfinite
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import TextIO

type Cell = str | int | float | bool | None
type Row = dict[str, Cell]


class ConversionError(ValueError):
    """An input file or path cannot be converted."""


def _normalize(value: Cell) -> Cell:
    if isinstance(value, str) and not value.strip():
        return None
    return value


def _unique_rows(rows: list[Row], columns: list[str]) -> Iterator[Row]:
    seen = set()
    for row in rows:
        # Fill absent fields and compare values in a consistent column order.
        cleaned = {column: _normalize(row.get(column)) for column in columns}
        # Python otherwise treats True, 1, and 1.0 as equal in a set.
        key = tuple((type(value), value) for value in cleaned.values())
        if key not in seen:
            seen.add(key)
            yield cleaned


def _check_paths(source: Path, destination: Path) -> None:
    if source.resolve() == destination.resolve() or (
        source.exists() and destination.exists() and source.samefile(destination)
    ):
        raise ConversionError("Input and output must be different files.")


@contextmanager
def _output_file(destination: Path) -> Iterator[TextIO]:
    # Place the temporary file beside the destination so replacement is atomic.
    temporary = NamedTemporaryFile(
        mode="w", encoding="utf-8", newline="", dir=destination.parent, delete=False
    )
    temporary_path = Path(temporary.name)
    try:
        with temporary:
            yield temporary
        temporary_path.replace(destination)
    finally:
        temporary_path.unlink(missing_ok=True)


def _read_csv(source: Path) -> tuple[list[str], list[Row]]:
    with source.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.reader(file, strict=True)
        try:
            columns = next(reader, [])
            if not columns or any(not column.strip() for column in columns):
                raise ConversionError("CSV requires non-blank column names in its header.")
            if len(set(columns)) != len(columns):
                raise ConversionError("CSV header contains duplicate column names.")

            rows = []
            for values in reader:
                if not values:
                    continue
                if len(values) != len(columns):
                    raise ConversionError(
                        f"CSV record ending on line {reader.line_num}: "
                        f"expected {len(columns)} fields, got {len(values)}."
                    )
                rows.append(dict(zip(columns, values, strict=True)))
        except csv.Error as error:
            raise ConversionError(f"Invalid CSV near line {reader.line_num}: {error}") from error
    return columns, rows


def _json_object(pairs: list[tuple[str, Cell]]) -> Row:
    row = {}
    for key, value in pairs:
        if key in row:
            raise ConversionError(f"JSON object contains a duplicate key: {key!r}.")
        row[key] = value
    return row


def _reject_json_constant(value: str) -> Cell:
    raise ConversionError(f"Invalid JSON numeric literal: {value}.")


def _read_json(source: Path) -> tuple[list[str], list[Row]]:
    with source.open(encoding="utf-8-sig") as file:
        try:
            rows = json.load(
                file, object_pairs_hook=_json_object, parse_constant=_reject_json_constant
            )
        except ConversionError:
            raise
        except (ValueError, RecursionError) as error:
            raise ConversionError(f"Invalid JSON: {error}") from error

    if not isinstance(rows, list):
        raise ConversionError("JSON input must be an array of objects.")

    columns = {}
    for index, row in enumerate(rows, start=1):
        if not isinstance(row, dict):
            raise ConversionError(f"JSON item {index} must be an object.")
        for column, value in row.items():
            if not column.strip():
                raise ConversionError(f"JSON item {index} has a blank field name.")
            if isinstance(value, (list, dict)):
                raise ConversionError(f"JSON item {index}, field {column!r} must be a scalar.")
            if isinstance(value, float) and not isfinite(value):
                raise ConversionError(f"JSON item {index}, field {column!r} must be finite.")
            columns[column] = None

    if not columns:
        raise ConversionError("JSON input needs at least one field to create a CSV header.")
    return list(columns), rows


def csv_to_json(source: Path, destination: Path) -> int:
    """Write cleaned CSV data as JSON and return the number of rows written."""
    _check_paths(source, destination)
    columns, rows = _read_csv(source)
    cleaned = list(_unique_rows(rows, columns))
    with _output_file(destination) as file:
        json.dump(cleaned, file, ensure_ascii=False, indent=2)
        file.write("\n")
    return len(cleaned)


def _csv_value(value: Cell) -> Cell:
    if isinstance(value, bool):
        return "true" if value else "false"
    return value


def json_to_csv(source: Path, destination: Path) -> int:
    """Write cleaned JSON data as CSV and return the number of rows written."""
    _check_paths(source, destination)
    columns, rows = _read_json(source)
    cleaned = _unique_rows(rows, columns)
    count = 0
    with _output_file(destination) as file:
        writer = csv.writer(file)
        writer.writerow(columns)
        for row in cleaned:
            writer.writerow(_csv_value(value) for value in row.values())
            count += 1
    return count
