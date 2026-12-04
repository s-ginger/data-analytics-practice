import json
import tempfile
import unittest
from pathlib import Path

import pandas as pd

import clean_sales

BASE_DIR = Path(__file__).resolve().parent
CORRUPTED = BASE_DIR / "data" / "sales_corrupted.csv"


class CleanSalesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not CORRUPTED.exists():
            raise unittest.SkipTest("Нет sales_corrupted.csv — запустите corrupt_sales.py")
        cls.tempdir = tempfile.TemporaryDirectory()
        root = Path(cls.tempdir.name)
        cls.first_dir = root / "first"
        cls.second_dir = root / "second"
        cls.first_report = root / "first_report.json"
        cls.second_report = root / "second_report.json"
        cls.report = clean_sales.run_cleaning(
            CORRUPTED, cls.first_dir, cls.first_report
        )
        clean_sales.run_cleaning(CORRUPTED, cls.second_dir, cls.second_report)

    @classmethod
    def tearDownClass(cls):
        cls.tempdir.cleanup()

    def test_balance_matches(self):
        report = self.report
        self.assertTrue(report["balance_ok"])
        self.assertEqual(
            report["input_rows"],
            report["clean_rows"] + report["duplicate_rows"] + report["quarantine_rows"],
        )

    def test_sale_id_unique(self):
        clean = pd.read_csv(self.first_dir / "sales.csv")
        self.assertTrue(clean["sale_id"].is_unique)

    def test_price_and_quantity_valid(self):
        clean = pd.read_csv(self.first_dir / "sales.csv")
        self.assertGreater(len(clean), 0)
        self.assertTrue((clean["price"] >= 0).all())
        self.assertTrue((clean["quantity"] > 0).all())

    def test_idempotent(self):
        first = (self.first_dir / "sales.csv").read_bytes()
        second = (self.second_dir / "sales.csv").read_bytes()
        self.assertEqual(first, second)
        self.assertEqual(
            json.loads(self.first_report.read_text(encoding="utf-8")),
            json.loads(self.second_report.read_text(encoding="utf-8")),
        )

    def test_recleaning_clean_file(self):
        third_dir = Path(self.tempdir.name) / "third"
        third_report = Path(self.tempdir.name) / "third_report.json"
        report = clean_sales.run_cleaning(
            self.first_dir / "sales.csv", third_dir, third_report
        )
        self.assertEqual(report["quarantine_rows"], 0)
        self.assertEqual(report["duplicate_rows"], 0)
        self.assertEqual(
            (self.first_dir / "sales.csv").read_bytes(),
            (third_dir / "sales.csv").read_bytes(),
        )

    def test_reasons_are_not_empty_for_rejected(self):
        report = self.report
        rejected = report["quarantine_rows"]
        self.assertGreater(rejected, 0)
        self.assertTrue(report["by_reason"])
        self.assertEqual(sum(report["by_reason"].values()) >= rejected, True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
