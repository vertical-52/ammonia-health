"""Regression tests for file, value and threshold comparisons."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

SPEC = importlib.util.spec_from_file_location(
    "compare_run", Path(__file__).resolve().parents[1] / "scripts/compare_run.py")
compare_run = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(compare_run)


class ComparisonTests(unittest.TestCase):
    def compare_rows(self, expected, actual):
        with tempfile.TemporaryDirectory() as directory:
            left, right = (Path(directory) / name for name in ("left.csv", "right.csv"))
            if expected is not None:
                left.write_text(expected)
            if actual is not None:
                right.write_text(actual)
            return compare_run.compare(left, right)[0]

    def test_exact_identifiers_and_order(self):
        for changed in ("code,value\n1,0.12\n002,0.24\n",
                        "code,value\n002,0.24\n001,0.12\n"):
            self.assertEqual(self.compare_rows("code,value\n001,0.12\n002,0.24\n", changed), "different")

    def test_missing_values_and_text(self):
        self.assertEqual(self.compare_rows("label,value\nNA,0.12\n", "label,value\n,0.12\n"), "different")

    def test_rounding_and_threshold_crossing(self):
        self.assertEqual(self.compare_rows("q\n0.12\n", "q\n0.120000000001\n"), "equivalent")
        self.assertEqual(self.compare_rows("q\n0.049999999999\n", "q\n0.050000000001\n"), "different")

    def test_added_and_missing(self):
        self.assertEqual(self.compare_rows(None, "value\n1\n"), "added")
        self.assertEqual(self.compare_rows("value\n1\n", None), "missing")
