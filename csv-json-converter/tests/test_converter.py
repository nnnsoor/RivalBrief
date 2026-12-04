import csv
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from csv_json_converter.converter import ConversionError, csv_to_json, json_to_csv

PROJECT = Path(__file__).resolve().parents[1]


class ConverterTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)
        self.source = self.folder / "input.txt"
        self.destination = self.folder / "output.txt"

    def write_input(self, content, encoding="utf-8"):
        self.source.write_text(content, encoding=encoding, newline="")

    def read_csv(self):
        with self.destination.open(encoding="utf-8", newline="") as file:
            return list(csv.reader(file))

    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, "-m", "csv_json_converter", *map(str, args)],
            cwd=PROJECT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
            check=False,
        )

    def test_csv_preserves_text_and_deduplicates_normalized_rows(self):
        self.write_input(
            'id,name,note\r\n001,Léa,"first, line\r\nsecond line"\r\n'
            '002,Olena,\r\n002,Olena,"  "\r\n\r\n',
            encoding="utf-8-sig",
        )
        self.assertEqual(csv_to_json(self.source, self.destination), 2)
        raw = self.destination.read_text(encoding="utf-8")
        self.assertIn("Léa", raw)
        self.assertEqual(
            json.loads(raw),
            [
                {"id": "001", "name": "Léa", "note": "first, line\r\nsecond line"},
                {"id": "002", "name": "Olena", "note": None},
            ],
        )

    def test_header_only_csv(self):
        self.write_input("id,name\n")
        self.assertEqual(csv_to_json(self.source, self.destination), 0)
        self.assertEqual(json.loads(self.destination.read_text(encoding="utf-8")), [])

    def test_invalid_csv(self):
        for content, message in [
            ("", "header"),
            ("id, \n1,2\n", "header"),
            ("id,id\n1,2\n", "duplicate"),
            ("id,name\n1\n", "line 2"),
            ("id\n1,2\n", "expected 1 fields, got 2"),
            ('id,name\n1,"unfinished', "Invalid CSV"),
        ]:
            with self.subTest(content=content):
                self.write_input(content)
                with self.assertRaisesRegex(ConversionError, message):
                    csv_to_json(self.source, self.destination)
                self.assertFalse(self.destination.exists())

    def test_json_combines_columns_and_normalizes_empty_fields(self):
        self.write_input(
            '[{"id":"001","paid":true,"note":null},'
            '{"paid":true,"id":"001"},'
            '{"note":"  ","id":"001","paid":true},'
            '{"id":"002","paid":false,"note":" a,b ","quantity":0}]',
            encoding="utf-8-sig",
        )
        self.assertEqual(json_to_csv(self.source, self.destination), 2)
        self.assertEqual(
            self.read_csv(),
            [
                ["id", "paid", "note", "quantity"],
                ["001", "true", "", ""],
                ["002", "false", " a,b ", "0"],
            ],
        )

    def test_json_deduplication_respects_scalar_types(self):
        self.write_input('[{"v":true},{"v":1},{"v":1.0},{"v":"1"},{"v":1}]')
        self.assertEqual(json_to_csv(self.source, self.destination), 4)
        self.assertEqual(self.read_csv(), [["v"], ["true"], ["1"], ["1.0"], ["1"]])

    def test_single_empty_column_round_trip(self):
        self.write_input('[{"note":null}]')
        self.assertEqual(json_to_csv(self.source, self.destination), 1)
        self.assertEqual(self.read_csv(), [["note"], [""]])
        self.assertEqual(csv_to_json(self.destination, self.source), 1)
        self.assertEqual(json.loads(self.source.read_text(encoding="utf-8")), [{"note": None}])

    def test_invalid_json(self):
        for content, message in [
            ("[", "Invalid JSON"),
            ("{}", "array"),
            ("[]", "at least one field"),
            ("[{}]", "at least one field"),
            ("[1]", "item 1"),
            ('[{" ":1}]', "blank field"),
            ('[{"id":1,"id":2}]', "duplicate key"),
            ('[{"id":[]}]', "scalar"),
            ('[{"id":{}}]', "scalar"),
            ('[{"id":NaN}]', "numeric literal"),
            ('[{"id":1e400}]', "finite"),
        ]:
            with self.subTest(content=content):
                self.write_input(content)
                with self.assertRaisesRegex(ConversionError, message):
                    json_to_csv(self.source, self.destination)
                self.assertFalse(self.destination.exists())

    def test_same_file_is_rejected(self):
        self.write_input("id\n1\n")
        with self.assertRaisesRegex(ConversionError, "different files"):
            csv_to_json(self.source, self.source)
        self.assertEqual(self.source.read_bytes(), b"id\n1\n")

    def test_write_failure_preserves_existing_output(self):
        # An unpaired surrogate can be decoded from JSON but cannot be written as UTF-8.
        self.write_input(r'[{"id":"\ud800"}]')
        self.destination.write_bytes(b"existing output")
        with self.assertRaises(UnicodeError):
            json_to_csv(self.source, self.destination)
        self.assertEqual(self.destination.read_bytes(), b"existing output")
        self.assertEqual(set(self.folder.iterdir()), {self.source, self.destination})

    def test_cli_converts_both_demos(self):
        csv_result = self.run_cli("csv-to-json", PROJECT / "examples/contacts.csv", self.destination)
        self.assertEqual(csv_result.returncode, 0, csv_result.stderr)
        self.assertIn("Wrote 3 row(s)", csv_result.stdout)
        expected_json = PROJECT / "examples/contacts.expected.json"
        self.assertEqual(
            json.loads(self.destination.read_text(encoding="utf-8")),
            json.loads(expected_json.read_text(encoding="utf-8")),
        )

        json_result = self.run_cli("json-to-csv", PROJECT / "examples/orders.json", self.destination)
        self.assertEqual(json_result.returncode, 0, json_result.stderr)
        self.assertIn("Wrote 3 row(s)", json_result.stdout)
        with (PROJECT / "examples/orders.expected.csv").open(
            encoding="utf-8", newline=""
        ) as expected_csv:
            self.assertEqual(self.read_csv(), list(csv.reader(expected_csv)))

    def test_cli_reports_errors_without_tracebacks(self):
        missing = self.run_cli("csv-to-json", self.source, self.destination)
        self.assertEqual(missing.returncode, 1)
        self.assertIn("Error:", missing.stderr)
        self.assertNotIn("Traceback", missing.stderr)
        self.assertFalse(self.destination.exists())

        self.source.write_bytes(b"id\n\xff\n")
        invalid_encoding = self.run_cli("csv-to-json", self.source, self.destination)
        self.assertEqual(invalid_encoding.returncode, 1)
        self.assertIn("utf-8", invalid_encoding.stderr)
        self.assertFalse(self.destination.exists())

        self.write_input("id\n1\n")
        bad_destination = self.run_cli("csv-to-json", self.source, self.folder / "missing" / "out")
        self.assertEqual(bad_destination.returncode, 1)
        self.assertIn("Error:", bad_destination.stderr)

    def test_cli_argument_error_and_help(self):
        invalid = self.run_cli("csv-to-json")
        self.assertEqual(invalid.returncode, 2)
        self.assertIn("usage:", invalid.stderr)
        help_result = self.run_cli("--help")
        self.assertEqual(help_result.returncode, 0)
        self.assertIn("json-to-csv", help_result.stdout)
