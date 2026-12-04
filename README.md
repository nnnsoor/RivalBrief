# RivalBrief

## CSV / JSON Converter

A Python 3.12 command-line tool that converts tabular files between CSV and JSON,
validates input, and cleans records during conversion. This portfolio project
uses the Python standard library. There are no packages to install.

## Run the demo

From the repository root, enter the project directory:

```sh
cd csv-json-converter
```

Check that `python --version` reports Python 3.12. On Windows, you can use
`py -3.12` in place of `python`. On macOS and Linux, use `python3.12`
if `python` points to another version.

```sh
python -m csv_json_converter --help
mkdir output
python -m csv_json_converter csv-to-json examples/contacts.csv output/contacts.json
python -m csv_json_converter json-to-csv examples/orders.json output/orders.csv
```

Create the `output` directory once. Each command writes three records. Compare
the results with [expected JSON](csv-json-converter/examples/contacts.expected.json)
and [expected CSV](csv-json-converter/examples/orders.expected.csv).

## Run the tests

From `csv-json-converter`, run:

```sh
python -m unittest discover -s tests -v
```

The suite covers both CLI commands, malformed files, UTF-8, quoted CSV fields,
empty values, and duplicate removal. It also checks that a failed write preserves
an existing output file.

## Conversion rules

- CSV input uses comma-separated fields and a header with unique, non-blank
  names. Non-blank cells become JSON strings, preserving values such as `001`.
  Empty or whitespace-only cells become `null`.
- JSON input is an array of flat objects with at least one field across the
  array. Field names become CSV columns in first-seen order. Missing fields,
  `null`, and whitespace-only strings become empty cells.
- Both commands keep the first occurrence of each distinct row after empty
  values are normalized. Input supports UTF-8 with or without a byte order mark.
- The output's parent directory must exist. A successful conversion replaces an
  existing output file. If conversion or writing fails, the existing output is
  preserved.

CSV stores values as text, so JSON numbers and booleans return as strings after
a round trip through CSV. The converter reads the full input into memory.

## Project layout

- [Source code](csv-json-converter/csv_json_converter/)
- [Example input and expected output](csv-json-converter/examples/)
- [Automated tests](csv-json-converter/tests/)
